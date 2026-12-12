"""FastAPI endpoints for structured, semantic, and hybrid student search."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.auth.dependencies import get_current_user, require_roles
from backend.schemas.search import StudentSearchRequest, StudentSearchResponse
from database.models import RoleName, User
from database.session import get_db
from search_engine.hybrid_search import StudentSearchEngine

router = APIRouter(prefix="/api/v1/search", tags=["Student Search Engine"])
_search_engine = StudentSearchEngine()


def get_search_engine() -> StudentSearchEngine:
    return _search_engine


@router.post("/students", response_model=StudentSearchResponse)
def search_students(
    payload: StudentSearchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    engine: StudentSearchEngine = Depends(get_search_engine),
) -> StudentSearchResponse:
    restrict_id: int | None = None
    if current_user.role and current_user.role.name == RoleName.STUDENT.value:
        if current_user.student_profile is None:
            return StudentSearchResponse(
                mode=payload.mode,
                total=0,
                page=payload.page,
                page_size=payload.page_size,
                total_pages=0,
                index_ready=engine.index_exists(),
                items=[],
            )
        restrict_id = current_user.student_profile.id

    res = engine.search(
        db,
        query=payload.query,
        mode=payload.mode,
        name=payload.name,
        registration_number=payload.registration_number,
        branch=payload.branch,
        min_cgpa=payload.min_cgpa,
        max_cgpa=payload.max_cgpa,
        semester=payload.semester,
        graduation_year=payload.graduation_year,
        skills=payload.skills,
        certification_query=payload.certification_query,
        project_query=payload.project_query,
        has_internship=payload.has_internship,
        internship_query=payload.internship_query,
        placement_status=payload.placement_status,
        eligible_only=payload.eligible_only,
        company_query=payload.company_query,
        job_role_query=payload.job_role_query,
        sort_by=payload.sort_by,
        page=payload.page,
        page_size=payload.page_size,
        restrict_student_id=restrict_id,
    )
    return StudentSearchResponse(**res)


@router.post("/reindex")
def rebuild_student_index(
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PLACEMENT_OFFICER)),
    engine: StudentSearchEngine = Depends(get_search_engine),
) -> dict[str, Any]:
    return engine.rebuild_index(db)
