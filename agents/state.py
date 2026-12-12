"""Shared typed LangGraph state definition for CampusIQ."""

from __future__ import annotations

from typing import Any, TypedDict


class CampusIQAgentState(TypedDict, total=False):
    user_query: str
    thread_id: str
    user_id: int
    user_role: str
    student_id: int | None
    conversation_history: list[dict[str, str]]
    plan: list[str]
    step_index: int
    selected_agent: str
    routing_reason: str
    extracted_params: dict[str, Any]
    status: str
    tool_calls: list[dict[str, Any]]
    tool_results: dict[str, Any]
    sources: list[dict[str, Any]]
    trace_events: list[dict[str, Any]]
    retry_count: int
    error: str | None
    final_answer: str
