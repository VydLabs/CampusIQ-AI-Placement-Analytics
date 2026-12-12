"""FastAPI endpoints for LLM health, institutional document upload, and RAG Q&A."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.auth.dependencies import get_current_user, require_roles
from database.models import RoleName, User
from database.session import get_db
from llm.client import LLMConfigurationError, LLMProviderError
from llm.rag_service import InstitutionalRAGService

router = APIRouter(prefix="/api/v1/rag", tags=["LLM & RAG"])
_rag_service = InstitutionalRAGService()


def get_rag_service() -> InstitutionalRAGService:
    return _rag_service


class RagQueryRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=10)


@router.get("/llm-health")
def llm_health(
    probe_remote: bool = False,
    _current_user: User = Depends(get_current_user),
    rag: InstitutionalRAGService = Depends(get_rag_service),
) -> dict[str, Any]:
    return rag.llm_service.health_check(probe_remote=probe_remote)


@router.post("/documents", status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    category: str = Form("Placement Policy"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PLACEMENT_OFFICER, RoleName.FACULTY)),
    rag: InstitutionalRAGService = Depends(get_rag_service),
) -> dict[str, Any]:
    content = await file.read()
    try:
        doc = rag.ingest_bytes(
            db,
            filename=file.filename or "document.pdf",
            content=content,
            category=category,
            uploaded_by_user_id=current_user.id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    return {
        "id": doc.id,
        "filename": doc.filename,
        "category": doc.category,
        "file_size_bytes": doc.file_size_bytes,
        "chunk_count": doc.chunk_count,
        "created_at": doc.created_at,
    }


@router.get("/documents")
def list_documents(
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
    rag: InstitutionalRAGService = Depends(get_rag_service),
) -> list[dict[str, Any]]:
    docs = rag.list_documents(db)
    return [
        {
            "id": d.id,
            "filename": d.filename,
            "category": d.category,
            "file_size_bytes": d.file_size_bytes,
            "chunk_count": d.chunk_count,
            "created_at": d.created_at,
        }
        for d in docs
    ]


@router.post("/query")
def query_documents(
    payload: RagQueryRequest,
    _current_user: User = Depends(get_current_user),
    rag: InstitutionalRAGService = Depends(get_rag_service),
) -> dict[str, Any]:
    try:
        return rag.answer_question(payload.question, top_k=payload.top_k)
    except LLMConfigurationError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except LLMProviderError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
