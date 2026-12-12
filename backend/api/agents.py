"""FastAPI endpoints for LangGraph AI assistant, conversation memory, and execution traces."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from agents.graph import CampusIQAgentOrchestrator
from agents.memory import (
    get_conversation_history,
    get_conversation_messages,
    get_or_create_conversation,
    list_user_conversations,
    list_user_execution_logs,
    persist_turn,
)
from agents.tools import AgentToolBox
from backend.api.rag import get_rag_service
from backend.api.search import get_search_engine
from backend.auth.dependencies import get_current_user
from database.models import User
from database.session import get_db
from llm.client import HuggingFaceLLMService, get_llm_service
from llm.rag_service import InstitutionalRAGService
from ml.predict import PlacementPredictor
from search_engine.hybrid_search import StudentSearchEngine

router = APIRouter(prefix="/api/v1/agents", tags=["LangGraph AI Agents"])
_predictor = PlacementPredictor()


def get_agent_llm_service() -> HuggingFaceLLMService:
    return get_llm_service()


def get_agent_predictor() -> PlacementPredictor:
    return _predictor


class AgentChatRequest(BaseModel):
    query: str = Field(min_length=2, max_length=3000)
    thread_id: str | None = Field(default=None, max_length=64)


@router.post("/chat")
def chat_with_agents(
    payload: AgentChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    search_engine: StudentSearchEngine = Depends(get_search_engine),
    rag_service: InstitutionalRAGService = Depends(get_rag_service),
    llm_service: HuggingFaceLLMService = Depends(get_agent_llm_service),
    predictor: PlacementPredictor = Depends(get_agent_predictor),
) -> dict[str, Any]:
    try:
        conv = get_or_create_conversation(
            db,
            user_id=current_user.id,
            thread_id=payload.thread_id,
            title_hint=payload.query[:60],
        )
        history = get_conversation_history(db, user_id=current_user.id, thread_id=conv.thread_id)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    role_name = current_user.role.name if current_user.role else "Student"
    student_id = current_user.student_profile.id if current_user.student_profile else None

    toolbox = AgentToolBox(
        db=db,
        user_role=role_name,
        user_student_id=student_id,
        search_engine=search_engine,
        rag_service=rag_service,
        predictor=predictor,
    )
    orchestrator = CampusIQAgentOrchestrator(toolbox=toolbox, llm_service=llm_service)

    result = orchestrator.run(
        {
            "user_query": payload.query,
            "thread_id": conv.thread_id,
            "user_id": current_user.id,
            "user_role": role_name,
            "student_id": student_id,
            "conversation_history": history,
        }
    )

    persist_turn(db, conversation=conv, user_id=current_user.id, user_query=payload.query, result=result)

    return {
        "thread_id": conv.thread_id,
        "user_query": payload.query,
        "selected_agent": result.get("selected_agent"),
        "plan": result.get("plan", []),
        "routing_reason": result.get("routing_reason"),
        "status": result.get("status"),
        "tool_calls": result.get("tool_calls", []),
        "tool_results": result.get("tool_results", {}),
        "sources": result.get("sources", []),
        "trace_events": result.get("trace_events", []),
        "error": result.get("error"),
        "duration_ms": result.get("duration_ms"),
        "final_answer": result.get("final_answer", ""),
    }


@router.get("/conversations")
def get_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    return list_user_conversations(db, current_user.id)


@router.get("/conversations/{thread_id}")
def get_thread_messages(
    thread_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    try:
        return get_conversation_messages(db, user_id=current_user.id, thread_id=thread_id)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc


@router.get("/executions")
def get_execution_history(
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    return list_user_execution_logs(db, current_user.id, limit=min(max(limit, 1), 200))
