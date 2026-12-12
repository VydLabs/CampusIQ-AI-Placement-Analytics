"""Report generation and CSV/PDF download endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from backend.auth.dependencies import require_roles
from backend.services.analytics_service import compute_placement_analytics
from database.models import RoleName, User
from database.session import get_db
from reports.exporters import analytics_to_csv_bytes, build_summary_pdf_bytes, students_to_csv_bytes
from search_engine.hybrid_search import StudentSearchEngine

router = APIRouter(prefix="/api/v1/reports", tags=["Reports & Exports"])


@router.get("/placement-summary")
def download_placement_summary(
    fmt: str = Query("csv", pattern="^(csv|pdf)$"),
    branch_id: int | None = Query(None, gt=0),
    graduation_year: int | None = Query(None, ge=2000, le=2100),
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PLACEMENT_OFFICER, RoleName.FACULTY)),
) -> Response:
    analytics = compute_placement_analytics(db, branch_id=branch_id, graduation_year=graduation_year)
    if fmt == "pdf":
        data = build_summary_pdf_bytes("CampusIQ Placement Analytics Report", analytics=analytics)
        return Response(
            content=data,
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="campusiq_placement_report.pdf"'},
        )
    data = analytics_to_csv_bytes(analytics)
    return Response(
        content=data,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="campusiq_placement_report.csv"'},
    )


@router.get("/students-export")
def download_students_export(
    fmt: str = Query("csv", pattern="^(csv|pdf)$"),
    branch: str | None = None,
    min_cgpa: float | None = Query(None, ge=0.0, le=10.0),
    placement_status: str | None = None,
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PLACEMENT_OFFICER, RoleName.FACULTY)),
) -> Response:
    engine = StudentSearchEngine()
    res = engine.search(
        db,
        mode="structured",
        branch=branch,
        min_cgpa=min_cgpa,
        placement_status=placement_status,
        page=1,
        page_size=500,
    )
    items = res["items"]
    if fmt == "pdf":
        data = build_summary_pdf_bytes("CampusIQ Student Directory Report", students=items)
        return Response(
            content=data,
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="campusiq_students_report.pdf"'},
        )
    data = students_to_csv_bytes(items)
    return Response(
        content=data,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="campusiq_students_report.csv"'},
    )
