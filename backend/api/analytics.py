"""Placement analytics FastAPI endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.auth.dependencies import require_roles
from backend.services.analytics_service import compute_placement_analytics
from database.models import RoleName, User
from database.session import get_db

router = APIRouter(prefix="/api/v1/analytics", tags=["Placement Analytics"])


@router.get("/overview")
def get_analytics_overview(
    branch_id: int | None = Query(None, gt=0),
    graduation_year: int | None = Query(None, ge=2000, le=2100),
    company_id: int | None = Query(None, gt=0),
    placement_status: str | None = None,
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PLACEMENT_OFFICER, RoleName.FACULTY)),
) -> dict[str, Any]:
    return compute_placement_analytics(
        db,
        branch_id=branch_id,
        graduation_year=graduation_year,
        company_id=company_id,
        placement_status=placement_status,
    )
