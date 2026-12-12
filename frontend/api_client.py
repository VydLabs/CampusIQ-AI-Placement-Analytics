"""HTTP client communicating strictly with CampusIQ FastAPI backend."""

from __future__ import annotations

import os
from typing import Any

import httpx
import streamlit as st

DEFAULT_API_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")


class ApiClientError(RuntimeError):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class CampusIQClient:
    """Thin authenticated HTTP client for FastAPI endpoints."""

    def __init__(self, base_url: str | None = None, token: str | None = None) -> None:
        self.base_url = (base_url or st.session_state.get("api_base_url") or DEFAULT_API_URL).rstrip("/")
        self.token = token if token is not None else st.session_state.get("auth_token")

    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        timeout: float = 45.0,
        raw_bytes: bool = False,
    ) -> Any:
        url = f"{self.base_url}{path}"
        clean_params = {k: v for k, v in (params or {}).items() if v is not None and v != ""}
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.request(
                    method=method,
                    url=url,
                    headers=self._headers(),
                    params=clean_params,
                    json=json_body,
                    files=files,
                    data=data,
                )
        except httpx.RequestError as exc:
            raise ApiClientError(503, f"Cannot reach FastAPI backend at {self.base_url}: {exc}") from exc

        if resp.status_code >= 400:
            try:
                detail = resp.json().get("detail", resp.text)
            except Exception:
                detail = resp.text or f"HTTP {resp.status_code}"
            raise ApiClientError(resp.status_code, str(detail))

        if raw_bytes:
            return resp.content
        if resp.status_code == 204 or not resp.content:
            return None
        return resp.json()

    def login(self, email: str, password: str) -> dict[str, Any]:
        return self.request("POST", "/api/v1/auth/login", json_body={"email": email, "password": password})

    def health(self) -> dict[str, Any]:
        return self.request("GET", "/api/v1/health", timeout=10.0)
