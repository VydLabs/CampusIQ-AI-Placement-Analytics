"""Real component health check router (no fake healthy states)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.config import settings
from backend.schemas.common import ComponentStatus, HealthResponse
from database.session import check_database_health, get_db

router = APIRouter(prefix="/api/v1/health", tags=["Health"])


@router.get("", response_model=HealthResponse)
def get_health(db: Session = Depends(get_db)) -> HealthResponse:
    db_ok, db_msg = check_database_health(db)

    model_file = settings.ML_MODEL_DIR / "placement_model.joblib"
    ml_ok = model_file.exists()

    faiss_students = settings.FAISS_INDEX_DIR / "students.index"
    faiss_rag = settings.FAISS_INDEX_DIR / "rag_docs.index"

    llm_pref = settings.LLM_PROVIDER.strip().lower() or "auto"
    ollama_model = settings.OLLAMA_MODEL.strip()
    hf_configured = bool(settings.HF_TOKEN.strip() or settings.HF_BASE_URL.strip() or settings.HF_LOCAL_FALLBACK_MODEL.strip())
    ollama_active = (llm_pref == "ollama" and bool(ollama_model)) or (
        llm_pref == "auto" and bool(ollama_model) and not settings.HF_TOKEN.strip() and not settings.HF_BASE_URL.strip()
    )

    if ollama_active:
        import httpx

        try:
            resp = httpx.get(f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/tags", timeout=2.5)
            resp.raise_for_status()
            names = [str(m.get("name", "")) for m in resp.json().get("models", [])]
            has_model = any(n == ollama_model or n.startswith(f"{ollama_model}:") for n in names)
            llm_healthy = has_model
            llm_status = "ready" if has_model else "missing_model"
            llm_detail = (
                f"Ollama ({ollama_model})"
                if has_model
                else f"Ollama running at {settings.OLLAMA_BASE_URL}, but model '{ollama_model}' not pulled"
            )
        except Exception as exc:
            llm_healthy = False
            llm_status = "unavailable"
            llm_detail = f"Ollama unreachable at {settings.OLLAMA_BASE_URL}: {exc}"
    else:
        llm_healthy = hf_configured
        llm_status = "configured" if hf_configured else "unconfigured"
        llm_detail = f"Model: {settings.HF_MODEL_ID}" if hf_configured else "Set OLLAMA_MODEL or HF_TOKEN in .env"

    components = [
        ComponentStatus(name="database", healthy=db_ok, status="ok" if db_ok else "unavailable", detail=db_msg),
        ComponentStatus(
            name="ml_model",
            healthy=ml_ok,
            status="ready" if ml_ok else "not_trained",
            detail=str(model_file) if ml_ok else "Run ml/train.py to train and persist model",
        ),
        ComponentStatus(
            name="student_faiss_index",
            healthy=faiss_students.exists(),
            status="ready" if faiss_students.exists() else "not_built",
            detail=str(faiss_students) if faiss_students.exists() else "Index not built yet",
        ),
        ComponentStatus(
            name="rag_faiss_index",
            healthy=faiss_rag.exists(),
            status="ready" if faiss_rag.exists() else "empty",
            detail=str(faiss_rag) if faiss_rag.exists() else "No institutional documents indexed yet",
        ),
        ComponentStatus(
            name="llm_provider",
            healthy=llm_healthy,
            status=llm_status,
            detail=llm_detail,
        ),
    ]
    overall = "healthy" if db_ok else "degraded"
    return HealthResponse(
        status=overall,
        app_name=settings.APP_NAME,
        environment=settings.APP_ENV,
        components=components,
    )
