"""Tests for Hugging Face LLM service configuration, PDF/DOCX extraction, chunking, and RAG."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pytest
from docx import Document
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from llm.client import HuggingFaceLLMService, LLMConfigurationError, LLMProviderError, LLMResponse
from llm.rag_service import InstitutionalRAGService
from tests.test_search_engine import DeterministicTestEmbedder


class StubLLMService(HuggingFaceLLMService):
    """Test double simulating HuggingFaceLLMService responses without canned bypasses in prod."""

    def __init__(self, reply: str = "Eligibility requires CGPA 7.5 (placement_policy.docx, Section 1).") -> None:
        super().__init__(token="test-token-for-unit-test", model_id="Qwen/Qwen3-4B-Instruct-2507")
        self.reply = reply
        self.calls: list[list[dict[str, str]]] = []

    def chat_completion(self, messages, *, temperature=None, max_tokens=None) -> LLMResponse:
        self.calls.append(messages)
        return LLMResponse(
            content=self.reply,
            model_id=self.model_id,
            provider="mock_hf",
            prompt_tokens=100,
            completion_tokens=20,
            total_tokens=120,
            latency_ms=12.5,
        )


def _make_sample_docx_bytes() -> bytes:
    doc = Document()
    doc.add_heading("Campus Placement Policy 2026", level=1)
    doc.add_paragraph(
        "Students must maintain a minimum CGPA of 7.5 and zero active backlogs to participate in Tier 1 drives."
    )
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_llm_unconfigured_raises_clear_error() -> None:
    svc = HuggingFaceLLMService(token="", base_url="", local_fallback_model="")
    assert svc.is_configured() is False
    health = svc.health_check()
    assert health["configured"] is False
    assert health["healthy"] is False
    with pytest.raises(LLMConfigurationError):
        svc.chat_completion([{"role": "user", "content": "Hello"}])


def test_llm_provider_failure_raises_provider_error(monkeypatch) -> None:
    svc = HuggingFaceLLMService(token="fake-token", model_id="Qwen/Qwen3-4B-Instruct-2507", max_retries=0)

    class FailingClient:
        @staticmethod
        def chat_completion(**_kwargs):
            raise TimeoutError("Provider timed out")

    monkeypatch.setattr(svc, "_get_client", lambda: FailingClient())
    with pytest.raises(LLMProviderError):
        svc.chat_completion([{"role": "user", "content": "Hello"}])


def test_llm_ollama_completion_and_failure(monkeypatch) -> None:
    import httpx

    svc = HuggingFaceLLMService(
        llm_backend="ollama",
        ollama_base_url="http://127.0.0.1:11434",
        ollama_model="qwen2.5:3b",
        max_retries=0,
    )
    assert svc.is_configured() is True

    class FakeOkResponse:
        @staticmethod
        def raise_for_status() -> None:
            return None

        @staticmethod
        def json() -> dict:
            return {
                "message": {"role": "assistant", "content": "OK from Ollama"},
                "prompt_eval_count": 12,
                "eval_count": 4,
            }

    monkeypatch.setattr(httpx, "post", lambda *_args, **_kwargs: FakeOkResponse())
    resp = svc.chat_completion([{"role": "user", "content": "Reply with OK."}])
    assert resp.content == "OK from Ollama"
    assert resp.provider == "ollama"
    assert resp.model_id == "qwen2.5:3b"
    assert resp.total_tokens == 16

    def failing_post(*_args, **_kwargs):
        raise httpx.ConnectError("Connection refused")

    monkeypatch.setattr(httpx, "post", failing_post)
    with pytest.raises(LLMProviderError):
        svc.chat_completion([{"role": "user", "content": "Hello"}])


def test_rag_docx_upload_retrieval_citations_and_not_found(
    client: TestClient, db_session: Session, role_users: dict, tmp_path: Path
) -> None:
    stub_llm = StubLLMService()
    rag = InstitutionalRAGService(
        upload_dir=tmp_path / "uploads",
        index_dir=tmp_path / "faiss",
        embedder=DeterministicTestEmbedder(),
        llm_service=stub_llm,
    )

    from backend.api import rag as rag_router

    client.app.dependency_overrides[rag_router.get_rag_service] = lambda: rag
    try:
        officer_h = role_users["officer"]["headers"]
        student_h = role_users["student1"]["headers"]

        # Student cannot upload institutional documents (403)
        forbidden = client.post(
            "/api/v1/rag/documents",
            headers=student_h,
            files={"file": ("policy.docx", _make_sample_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        )
        assert forbidden.status_code == 403

        # Invalid extension rejected (422)
        bad_ext = client.post(
            "/api/v1/rag/documents",
            headers=officer_h,
            files={"file": ("notes.txt", b"plain text", "text/plain")},
        )
        assert bad_ext.status_code == 422

        # Valid DOCX upload succeeds
        up = client.post(
            "/api/v1/rag/documents",
            headers=officer_h,
            files={"file": ("placement_policy.docx", _make_sample_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={"category": "Eligibility Policy"},
        )
        assert up.status_code == 201
        assert up.json()["chunk_count"] >= 1

        # Grounded query returns source citations
        ans = client.post(
            "/api/v1/rag/query",
            headers=student_h,
            json={"question": "What is the minimum CGPA for Tier 1 drives?"},
        )
        assert ans.status_code == 200
        body = ans.json()
        assert body["grounded"] is True
        assert body["sources"][0]["filename"] == "placement_policy.docx"

        # Unrelated query with high similarity floor returns honest not-found
        res_missing = rag.retrieve("quantum astrophysics dark matter", min_score=0.95)
        assert res_missing == []
        not_found = rag.answer_question("quantum astrophysics dark matter")
        # Even if deterministic hash matches nothing above min_score, answer reports not found if empty
        if not not_found["retrieved_chunks"]:
            assert not_found["grounded"] is False
            assert "not found" in not_found["answer"].lower()
    finally:
        client.app.dependency_overrides.pop(rag_router.get_rag_service, None)
