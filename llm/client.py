"""Hugging Face pretrained LLM service layer for CampusIQ.

Uses `huggingface_hub.InferenceClient` for `Qwen/Qwen3-4B-Instruct-2507`
(or an explicit dedicated endpoint / optional local Transformers fallback).
Never returns canned fake responses when unconfigured or failing.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

from backend.config import settings

logger = logging.getLogger("campusiq.llm")


class LLMConfigurationError(RuntimeError):
    """Raised when no valid Hugging Face provider/token is configured."""


class LLMProviderError(RuntimeError):
    """Raised when the configured LLM provider fails after bounded retries."""


@dataclass
class LLMResponse:
    content: str
    model_id: str
    provider: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    latency_ms: float = 0.0


class HuggingFaceLLMService:
    """Shared LLM service across RAG and LangGraph agent workflows."""

    def __init__(
        self,
        *,
        token: str | None = None,
        model_id: str | None = None,
        provider: str | None = None,
        base_url: str | None = None,
        local_fallback_model: str | None = None,
        llm_backend: str | None = None,
        ollama_base_url: str | None = None,
        ollama_model: str | None = None,
        timeout_seconds: float | None = None,
        max_retries: int | None = None,
    ) -> None:
        self.token = (token if token is not None else settings.HF_TOKEN).strip()
        self.model_id = (model_id or settings.HF_MODEL_ID).strip()
        self.provider = (provider if provider is not None else settings.HF_PROVIDER).strip() or "auto"
        self.base_url = (base_url if base_url is not None else settings.HF_BASE_URL).strip()
        self.local_fallback_model = (
            local_fallback_model if local_fallback_model is not None else settings.HF_LOCAL_FALLBACK_MODEL
        ).strip()

        explicitly_cleared_hf = (
            token == ""
            and base_url == ""
            and local_fallback_model == ""
            and llm_backend is None
            and ollama_model is None
        )
        if explicitly_cleared_hf:
            self.llm_backend = "huggingface"
            self.ollama_base_url = (ollama_base_url or settings.OLLAMA_BASE_URL).strip().rstrip("/")
            self.ollama_model = ""
        else:
            self.llm_backend = (
                llm_backend if llm_backend is not None else settings.LLM_PROVIDER
            ).strip().lower() or "auto"
            self.ollama_base_url = (
                ollama_base_url if ollama_base_url is not None else settings.OLLAMA_BASE_URL
            ).strip().rstrip("/")
            self.ollama_model = (ollama_model if ollama_model is not None else settings.OLLAMA_MODEL).strip()

        self.timeout_seconds = timeout_seconds if timeout_seconds is not None else settings.LLM_TIMEOUT_SECONDS
        self.max_retries = max_retries if max_retries is not None else settings.LLM_MAX_RETRIES
        self._client = None
        self._local_pipeline = None

    def _should_use_ollama(self) -> bool:
        if self.llm_backend == "ollama":
            return bool(self.ollama_model)
        if self.llm_backend == "auto":
            return bool(self.ollama_model) and not self.token and not self.base_url
        return False

    def is_configured(self) -> bool:
        return bool(self._should_use_ollama() or self.token or self.base_url or self.local_fallback_model)

    def _build_client(self):
        from huggingface_hub import InferenceClient

        if self.base_url:
            return InferenceClient(
                base_url=self.base_url,
                token=self.token or None,
                timeout=self.timeout_seconds,
            )
        if not self.token:
            raise LLMConfigurationError(
                "HF_TOKEN is not configured. Set HF_TOKEN (or HF_BASE_URL / HF_LOCAL_FALLBACK_MODEL) in campusiq/.env."
            )
        kwargs: dict[str, Any] = {
            "model": self.model_id,
            "token": self.token,
            "timeout": self.timeout_seconds,
        }
        if self.provider and self.provider != "auto":
            kwargs["provider"] = self.provider
        return InferenceClient(**kwargs)

    def _get_client(self):
        if self._client is None:
            self._client = self._build_client()
        return self._client

    def _local_generate(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        if not self.local_fallback_model:
            raise LLMConfigurationError("Local fallback model is not configured.")
        from transformers import pipeline

        if self._local_pipeline is None:
            self._local_pipeline = pipeline(
                "text-generation",
                model=self.local_fallback_model,
                device_map="auto",
            )
        start = time.perf_counter()
        prompt_text = "\n".join(f"{m['role'].upper()}: {m['content']}" for m in messages) + "\nASSISTANT:"
        outputs = self._local_pipeline(
            prompt_text,
            max_new_tokens=max_tokens,
            temperature=max(temperature, 0.01),
            do_sample=temperature > 0,
            return_full_text=False,
        )
        content = str(outputs[0]["generated_text"]).strip()
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return LLMResponse(
            content=content,
            model_id=self.local_fallback_model,
            provider="local_transformers",
            latency_ms=latency_ms,
        )

    def _ollama_chat_completion(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        import httpx

        if not self.ollama_model:
            raise LLMConfigurationError("OLLAMA_MODEL is not configured.")
        url = f"{self.ollama_base_url}/api/chat"
        payload = {
            "model": self.ollama_model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        }
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            start = time.perf_counter()
            try:
                resp = httpx.post(url, json=payload, timeout=self.timeout_seconds)
                resp.raise_for_status()
                data = resp.json()
                latency_ms = round((time.perf_counter() - start) * 1000, 2)
                content = str((data.get("message") or {}).get("content") or "").strip()
                prompt_toks = data.get("prompt_eval_count")
                comp_toks = data.get("eval_count")
                total_toks = (
                    (int(prompt_toks or 0) + int(comp_toks or 0))
                    if (prompt_toks is not None or comp_toks is not None)
                    else None
                )
                logger.info(
                    "Ollama LLM chat completion succeeded",
                    extra={
                        "extra_fields": {
                            "model": self.ollama_model,
                            "provider": "ollama",
                            "prompt_tokens": prompt_toks,
                            "completion_tokens": comp_toks,
                            "total_tokens": total_toks,
                            "latency_ms": latency_ms,
                        }
                    },
                )
                return LLMResponse(
                    content=content,
                    model_id=self.ollama_model,
                    provider="ollama",
                    prompt_tokens=prompt_toks,
                    completion_tokens=comp_toks,
                    total_tokens=total_toks,
                    latency_ms=latency_ms,
                )
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "Ollama completion attempt failed",
                    extra={"extra_fields": {"attempt": attempt + 1, "error_type": type(exc).__name__}},
                )
                if attempt < self.max_retries:
                    time.sleep(min(2.0 * (attempt + 1), 5.0))

        raise LLMProviderError(
            f"Ollama inference failed for model '{self.ollama_model}' at {self.ollama_base_url} "
            f"after {self.max_retries + 1} attempt(s): {last_exc}"
        )

    def chat_completion(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        """Execute chat completion with bounded retries and safe telemetry."""
        if not self.is_configured():
            raise LLMConfigurationError(
                "No LLM provider is configured. Set OLLAMA_MODEL (for Ollama), HF_TOKEN (for Qwen/Qwen3-4B-Instruct-2507), "
                "HF_BASE_URL, or HF_LOCAL_FALLBACK_MODEL in campusiq/.env."
            )

        temp = settings.LLM_TEMPERATURE if temperature is None else temperature
        toks = settings.LLM_MAX_TOKENS if max_tokens is None else max_tokens

        if self._should_use_ollama():
            return self._ollama_chat_completion(messages, temp, toks)

        if not self.token and not self.base_url and self.local_fallback_model:
            return self._local_generate(messages, temp, toks)

        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            start = time.perf_counter()
            try:
                client = self._get_client()
                completion = client.chat_completion(
                    messages=messages,
                    model=self.model_id if not self.base_url else None,
                    temperature=temp,
                    max_tokens=toks,
                )
                latency_ms = round((time.perf_counter() - start) * 1000, 2)
                content = (completion.choices[0].message.content or "").strip()
                usage = getattr(completion, "usage", None)
                prompt_toks = getattr(usage, "prompt_tokens", None) if usage else None
                comp_toks = getattr(usage, "completion_tokens", None) if usage else None
                total_toks = getattr(usage, "total_tokens", None) if usage else None

                logger.info(
                    "LLM chat completion succeeded",
                    extra={
                        "extra_fields": {
                            "model": self.model_id,
                            "provider": self.provider if not self.base_url else "dedicated_endpoint",
                            "prompt_tokens": prompt_toks,
                            "completion_tokens": comp_toks,
                            "total_tokens": total_toks,
                            "latency_ms": latency_ms,
                        }
                    },
                )
                return LLMResponse(
                    content=content,
                    model_id=self.model_id,
                    provider=self.provider if not self.base_url else "dedicated_endpoint",
                    prompt_tokens=prompt_toks,
                    completion_tokens=comp_toks,
                    total_tokens=total_toks,
                    latency_ms=latency_ms,
                )
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "LLM completion attempt failed",
                    extra={"extra_fields": {"attempt": attempt + 1, "error_type": type(exc).__name__}},
                )
                if attempt < self.max_retries:
                    time.sleep(min(2.0 * (attempt + 1), 5.0))

        if self.local_fallback_model:
            return self._local_generate(messages, temp, toks)

        raise LLMProviderError(
            f"Hugging Face inference failed for model '{self.model_id}' after {self.max_retries + 1} attempt(s): {last_exc}"
        )

    def health_check(self, probe_remote: bool = False) -> dict[str, Any]:
        """Return honest configuration and optional live inference status."""
        if not self.is_configured():
            return {
                "configured": False,
                "healthy": False,
                "model_id": self.model_id,
                "provider": self.provider,
                "detail": "OLLAMA_MODEL / HF_TOKEN / HF_BASE_URL / HF_LOCAL_FALLBACK_MODEL not configured.",
            }
        if self._should_use_ollama() and not probe_remote:
            import httpx

            try:
                resp = httpx.get(f"{self.ollama_base_url}/api/tags", timeout=3.0)
                resp.raise_for_status()
                names = [str(m.get("name", "")) for m in resp.json().get("models", [])]
                has_model = any(n == self.ollama_model or n.startswith(f"{self.ollama_model}:") for n in names)
                return {
                    "configured": True,
                    "healthy": has_model,
                    "model_id": self.ollama_model,
                    "provider": "ollama",
                    "detail": (
                        f"Ollama reachable and model '{self.ollama_model}' is available."
                        if has_model
                        else f"Ollama running at {self.ollama_base_url}, but '{self.ollama_model}' is not pulled."
                    ),
                }
            except Exception as exc:
                return {
                    "configured": True,
                    "healthy": False,
                    "model_id": self.ollama_model,
                    "provider": "ollama",
                    "detail": f"Ollama unreachable at {self.ollama_base_url}: {exc}",
                }
        if not probe_remote:
            return {
                "configured": True,
                "healthy": True,
                "model_id": self.model_id,
                "provider": self.provider if not self.base_url else "dedicated_endpoint",
                "detail": "Credentials configured (live inference probe not executed).",
            }
        try:
            resp = self.chat_completion(
                [{"role": "user", "content": "Reply with OK."}],
                temperature=0.0,
                max_tokens=16,
            )
            return {
                "configured": True,
                "healthy": True,
                "model_id": resp.model_id,
                "provider": resp.provider,
                "latency_ms": resp.latency_ms,
                "detail": "Live inference check passed.",
            }
        except Exception as exc:
            return {
                "configured": True,
                "healthy": False,
                "model_id": self.model_id,
                "provider": self.provider,
                "detail": str(exc),
            }


_default_llm_service: HuggingFaceLLMService | None = None


def get_llm_service() -> HuggingFaceLLMService:
    global _default_llm_service
    if _default_llm_service is None:
        _default_llm_service = HuggingFaceLLMService()
    return _default_llm_service
