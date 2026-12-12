"""User-isolated conversation memory and execution trace persistence."""

from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy.orm import Session

from backend.exceptions import NotFoundError
from database.models import AgentConversation, AgentExecutionLog, AgentMessage


def get_or_create_conversation(
    db: Session,
    *,
    user_id: int,
    thread_id: str | None = None,
    title_hint: str = "New Conversation",
) -> AgentConversation:
    """Fetch user-owned conversation by thread_id or create a new isolated thread."""
    if thread_id:
        conv = db.query(AgentConversation).filter(AgentConversation.thread_id == thread_id).first()
        if conv is not None:
            if conv.user_id != user_id:
                raise PermissionError("You do not have access to this conversation thread.")
            return conv

    new_thread_id = thread_id or f"thread_{uuid.uuid4().hex[:16]}"
    conv = AgentConversation(
        thread_id=new_thread_id,
        user_id=user_id,
        title=title_hint[:180],
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


def get_conversation_history(db: Session, *, user_id: int, thread_id: str, limit: int = 12) -> list[dict[str, str]]:
    conv = db.query(AgentConversation).filter(AgentConversation.thread_id == thread_id).first()
    if conv is None:
        return []
    if conv.user_id != user_id:
        raise PermissionError("You do not have access to this conversation thread.")
    msgs = (
        db.query(AgentMessage)
        .filter(AgentMessage.conversation_id == conv.id)
        .order_by(AgentMessage.id.asc())
        .all()
    )
    return [{"role": m.role, "content": m.content} for m in msgs[-limit:]]


def persist_turn(
    db: Session,
    *,
    conversation: AgentConversation,
    user_id: int,
    user_query: str,
    result: dict[str, Any],
) -> AgentExecutionLog:
    """Persist user message, assistant message, and full LangGraph execution trace."""
    db.add(AgentMessage(conversation_id=conversation.id, role="user", content=user_query))
    db.add(
        AgentMessage(
            conversation_id=conversation.id,
            role="assistant",
            content=result.get("final_answer", ""),
            metadata_json=json.dumps(
                {
                    "selected_agent": result.get("selected_agent"),
                    "status": result.get("status"),
                    "sources": result.get("sources", []),
                    "tool_calls": result.get("tool_calls", []),
                },
                default=str,
            ),
        )
    )
    log_entry = AgentExecutionLog(
        conversation_id=conversation.id,
        user_id=user_id,
        user_query=user_query,
        selected_agent=str(result.get("selected_agent") or "supervisor"),
        routing_reason=result.get("routing_reason"),
        status=str(result.get("status") or "Completed"),
        tools_called_json=json.dumps(result.get("tool_calls", []), default=str),
        sources_json=json.dumps(result.get("sources", []), default=str),
        trace_json=json.dumps(result.get("trace_events", []), default=str),
        error_message=result.get("error"),
        duration_ms=result.get("duration_ms"),
    )
    db.add(log_entry)
    db.commit()
    db.refresh(log_entry)
    return log_entry


def list_user_conversations(db: Session, user_id: int) -> list[dict[str, Any]]:
    convs = (
        db.query(AgentConversation)
        .filter(AgentConversation.user_id == user_id)
        .order_by(AgentConversation.updated_at.desc())
        .all()
    )
    return [
        {
            "id": c.id,
            "thread_id": c.thread_id,
            "title": c.title,
            "created_at": c.created_at,
            "updated_at": c.updated_at,
        }
        for c in convs
    ]


def list_user_execution_logs(db: Session, user_id: int, limit: int = 50) -> list[dict[str, Any]]:
    logs = (
        db.query(AgentExecutionLog)
        .filter(AgentExecutionLog.user_id == user_id)
        .order_by(AgentExecutionLog.id.desc())
        .limit(limit)
        .all()
    )
    out = []
    for l in logs:
        out.append(
            {
                "id": l.id,
                "user_query": l.user_query,
                "selected_agent": l.selected_agent,
                "routing_reason": l.routing_reason,
                "status": l.status,
                "tools_called": json.loads(l.tools_called_json) if l.tools_called_json else [],
                "sources": json.loads(l.sources_json) if l.sources_json else [],
                "trace_events": json.loads(l.trace_json) if l.trace_json else [],
                "error_message": l.error_message,
                "duration_ms": l.duration_ms,
                "created_at": l.created_at,
            }
        )
    return out


def get_conversation_messages(db: Session, *, user_id: int, thread_id: str) -> list[dict[str, Any]]:
    conv = db.query(AgentConversation).filter(AgentConversation.thread_id == thread_id).first()
    if conv is None:
        raise NotFoundError("Conversation thread not found.")
    if conv.user_id != user_id:
        raise PermissionError("You do not have access to this conversation thread.")
    msgs = (
        db.query(AgentMessage)
        .filter(AgentMessage.conversation_id == conv.id)
        .order_by(AgentMessage.id.asc())
        .all()
    )
    return [
        {
            "role": m.role,
            "content": m.content,
            "metadata": json.loads(m.metadata_json) if m.metadata_json else {},
            "created_at": m.created_at,
        }
        for m in msgs
    ]
