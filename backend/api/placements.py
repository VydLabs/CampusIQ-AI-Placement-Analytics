"""Companies, placement drives, applications, interview rounds, and offers router."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.auth.dependencies import ensure_student_access, get_current_user, require_roles
from backend.schemas.common import PaginatedResponse
from backend.schemas.placement import (
    ApplicationCreate,
    ApplicationRead,
    ApplicationStatusUpdate,
    CompanyCreate,
    CompanyRead,
    CompanyUpdate,
    InterviewRoundCreate,
    InterviewRoundRead,
    InterviewRoundUpdate,
    OfferCreate,
    OfferRead,
    OfferUpdate,
    PlacementDriveCreate,
    PlacementDriveRead,
    PlacementDriveUpdate,
)
from backend.services.placement_service import (
    add_interview_round,
    create_application,
    create_company,
    create_drive,
    create_offer,
    list_applications,
    list_companies,
    list_drives,
    list_interview_rounds,
    list_offers,
    update_application_status,
    update_company,
    update_drive,
    update_interview_round,
    update_offer,
)
from database.models import Application, RoleName, User
from database.session import get_db

router = APIRouter(prefix="/api/v1", tags=["Placements & Drives"])


# --- Companies ---
@router.post("/companies", response_model=CompanyRead, status_code=status.HTTP_201_CREATED)
def api_create_company(
    payload: CompanyCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PLACEMENT_OFFICER)),
) -> CompanyRead:
    return CompanyRead.model_validate(create_company(db, payload, actor_id=current_user.id))


@router.get("/companies", response_model=PaginatedResponse[CompanyRead])
def api_list_companies(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: str | None = None,
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> PaginatedResponse[CompanyRead]:
    items, total, total_pages = list_companies(db, page=page, page_size=page_size, search=q)
    return PaginatedResponse(
        items=[CompanyRead.model_validate(c) for c in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.patch("/companies/{company_id}", response_model=CompanyRead)
def api_update_company(
    company_id: int,
    payload: CompanyUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PLACEMENT_OFFICER)),
) -> CompanyRead:
    return CompanyRead.model_validate(update_company(db, company_id, payload, actor_id=current_user.id))


# --- Placement Drives ---
@router.post("/drives", response_model=PlacementDriveRead, status_code=status.HTTP_201_CREATED)
def api_create_drive(
    payload: PlacementDriveCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PLACEMENT_OFFICER)),
) -> PlacementDriveRead:
    return create_drive(db, payload, actor_id=current_user.id)


@router.get("/drives", response_model=PaginatedResponse[PlacementDriveRead])
def api_list_drives(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    company_id: int | None = Query(None, gt=0),
    status_filter: str | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> PaginatedResponse[PlacementDriveRead]:
    items, total, total_pages = list_drives(
        db, page=page, page_size=page_size, company_id=company_id, status=status_filter
    )
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size, total_pages=total_pages)


@router.patch("/drives/{drive_id}", response_model=PlacementDriveRead)
def api_update_drive(
    drive_id: int,
    payload: PlacementDriveUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PLACEMENT_OFFICER)),
) -> PlacementDriveRead:
    return update_drive(db, drive_id, payload, actor_id=current_user.id)


# --- Applications ---
@router.post("/applications", response_model=ApplicationRead, status_code=status.HTTP_201_CREATED)
def api_create_application(
    payload: ApplicationCreate,
    enforce_eligibility: bool = Query(True),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApplicationRead:
    ensure_student_access(current_user, payload.student_id)
    if current_user.role and current_user.role.name == RoleName.FACULTY.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Faculty cannot create applications.")
    return create_application(db, payload, actor_id=current_user.id, enforce_eligibility=enforce_eligibility)


@router.get("/applications", response_model=PaginatedResponse[ApplicationRead])
def api_list_applications(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    student_id: int | None = Query(None, gt=0),
    drive_id: int | None = Query(None, gt=0),
    status_filter: str | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PaginatedResponse[ApplicationRead]:
    if current_user.role and current_user.role.name == RoleName.STUDENT.value:
        if current_user.student_profile is None:
            return PaginatedResponse(items=[], total=0, page=page, page_size=page_size, total_pages=0)
        student_id = current_user.student_profile.id

    items, total, total_pages = list_applications(
        db, page=page, page_size=page_size, student_id=student_id, drive_id=drive_id, status=status_filter
    )
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size, total_pages=total_pages)


@router.patch("/applications/{application_id}/status", response_model=ApplicationRead)
def api_update_application_status(
    application_id: int,
    payload: ApplicationStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PLACEMENT_OFFICER)),
) -> ApplicationRead:
    return update_application_status(db, application_id, payload, actor_id=current_user.id)


# --- Interview Rounds ---
@router.post("/applications/{application_id}/interviews", response_model=InterviewRoundRead, status_code=status.HTTP_201_CREATED)
def api_add_interview_round(
    application_id: int,
    payload: InterviewRoundCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PLACEMENT_OFFICER)),
) -> InterviewRoundRead:
    return InterviewRoundRead.model_validate(add_interview_round(db, application_id, payload, actor_id=current_user.id))


@router.get("/applications/{application_id}/interviews", response_model=list[InterviewRoundRead])
def api_list_interview_rounds(
    application_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[InterviewRoundRead]:
    app_obj = db.query(Application).filter(Application.id == application_id).first()
    if app_obj is not None:
        ensure_student_access(current_user, app_obj.student_id)
    return [InterviewRoundRead.model_validate(r) for r in list_interview_rounds(db, application_id)]


@router.patch("/interviews/{round_id}", response_model=InterviewRoundRead)
def api_update_interview_round(
    round_id: int,
    payload: InterviewRoundUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PLACEMENT_OFFICER)),
) -> InterviewRoundRead:
    return InterviewRoundRead.model_validate(update_interview_round(db, round_id, payload, actor_id=current_user.id))


# --- Offers ---
@router.post("/offers", response_model=OfferRead, status_code=status.HTTP_201_CREATED)
def api_create_offer(
    payload: OfferCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PLACEMENT_OFFICER)),
) -> OfferRead:
    return create_offer(db, payload, actor_id=current_user.id)


@router.get("/offers", response_model=PaginatedResponse[OfferRead])
def api_list_offers(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    student_id: int | None = Query(None, gt=0),
    offer_status: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PaginatedResponse[OfferRead]:
    if current_user.role and current_user.role.name == RoleName.STUDENT.value:
        if current_user.student_profile is None:
            return PaginatedResponse(items=[], total=0, page=page, page_size=page_size, total_pages=0)
        student_id = current_user.student_profile.id

    items, total, total_pages = list_offers(
        db, page=page, page_size=page_size, student_id=student_id, offer_status=offer_status
    )
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size, total_pages=total_pages)


@router.patch("/offers/{offer_id}", response_model=OfferRead)
def api_update_offer(
    offer_id: int,
    payload: OfferUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PLACEMENT_OFFICER, RoleName.STUDENT)),
) -> OfferRead:
    if current_user.role and current_user.role.name == RoleName.STUDENT.value:
        # Student can only accept/reject their own offer; cannot mark joining or arbitrary fields
        from database.models import PlacementOffer

        offer = db.query(PlacementOffer).filter(PlacementOffer.id == offer_id).first()
        if offer is not None:
            ensure_student_access(current_user, offer.application.student_id)
        if payload.offer_status not in (None, "Offer accepted", "Offer rejected"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Students may only mark an offer as 'Offer accepted' or 'Offer rejected'.",
            )
        if payload.joining_status is not None or payload.joining_date is not None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only Placement Officers or Administrators may update joining status.",
            )
    return update_offer(db, offer_id, payload, actor_id=current_user.id)
