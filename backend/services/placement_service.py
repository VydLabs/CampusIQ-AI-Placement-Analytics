"""Company, placement drive, application, interview round, and offer services."""

from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from backend.exceptions import ConflictError, NotFoundError, ValidationAppError
from backend.repositories.base import paginate_query, record_audit_log
from backend.schemas.placement import (
    ApplicationCreate,
    ApplicationRead,
    ApplicationStatusUpdate,
    CompanyCreate,
    CompanyUpdate,
    InterviewRoundCreate,
    InterviewRoundUpdate,
    OfferCreate,
    OfferRead,
    OfferUpdate,
    PlacementDriveCreate,
    PlacementDriveRead,
    PlacementDriveUpdate,
)
from database.models import (
    Application,
    ApplicationStatus,
    Company,
    InterviewRound,
    JoiningStatus,
    PlacementDrive,
    PlacementOffer,
    Student,
)


def create_company(db: Session, payload: CompanyCreate, actor_id: int | None = None) -> Company:
    name = payload.name.strip()
    if db.query(Company).filter(func.lower(Company.name) == name.lower()).first():
        raise ConflictError(f"Company '{name}' already exists.")
    company = Company(**{**payload.model_dump(), "name": name})
    db.add(company)
    db.flush()
    record_audit_log(db, user_id=actor_id, action="COMPANY_CREATED", resource_type="company", resource_id=company.id)
    db.commit()
    db.refresh(company)
    return company


def list_companies(db: Session, page: int = 1, page_size: int = 20, search: str | None = None) -> tuple[list[Company], int, int]:
    q = db.query(Company)
    if search:
        q = q.filter(Company.name.ilike(f"%{search.strip()}%"))
    q = q.order_by(Company.name.asc())
    return paginate_query(q, page, page_size)


def update_company(db: Session, company_id: int, payload: CompanyUpdate, actor_id: int | None = None) -> Company:
    company = db.query(Company).filter(Company.id == company_id).first()
    if company is None:
        raise NotFoundError(f"Company id={company_id} not found.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(company, field, value)
    record_audit_log(db, user_id=actor_id, action="COMPANY_UPDATED", resource_type="company", resource_id=company.id)
    db.commit()
    db.refresh(company)
    return company


def _to_drive_read(drive: PlacementDrive) -> PlacementDriveRead:
    return PlacementDriveRead(
        id=drive.id,
        company_id=drive.company_id,
        company_name=drive.company.name if drive.company else None,
        drive_title=drive.drive_title,
        job_role=drive.job_role,
        academic_year=drive.academic_year,
        drive_date=drive.drive_date,
        application_deadline=drive.application_deadline,
        min_cgpa=drive.min_cgpa,
        max_backlogs=drive.max_backlogs,
        eligible_branches=drive.eligible_branches,
        target_graduation_year=drive.target_graduation_year,
        package_lpa_min=drive.package_lpa_min,
        package_lpa_max=drive.package_lpa_max,
        job_location=drive.job_location,
        status=drive.status,
        description=drive.description,
        is_demo=drive.is_demo,
        created_at=drive.created_at,
        updated_at=drive.updated_at,
    )


def create_drive(db: Session, payload: PlacementDriveCreate, actor_id: int | None = None) -> PlacementDriveRead:
    if not db.query(Company).filter(Company.id == payload.company_id).first():
        raise NotFoundError(f"Company id={payload.company_id} not found.")
    if payload.package_lpa_min is not None and payload.package_lpa_max is not None:
        if payload.package_lpa_min > payload.package_lpa_max:
            raise ValidationAppError("package_lpa_min cannot exceed package_lpa_max.")

    drive = PlacementDrive(**payload.model_dump())
    db.add(drive)
    db.flush()
    record_audit_log(db, user_id=actor_id, action="DRIVE_CREATED", resource_type="placement_drive", resource_id=drive.id)
    db.commit()
    drive = db.query(PlacementDrive).options(joinedload(PlacementDrive.company)).filter(PlacementDrive.id == drive.id).one()
    return _to_drive_read(drive)


def list_drives(
    db: Session, page: int = 1, page_size: int = 20, company_id: int | None = None, status: str | None = None
) -> tuple[list[PlacementDriveRead], int, int]:
    q = db.query(PlacementDrive).options(joinedload(PlacementDrive.company))
    if company_id is not None:
        q = q.filter(PlacementDrive.company_id == company_id)
    if status:
        q = q.filter(PlacementDrive.status == status)
    q = q.order_by(PlacementDrive.id.desc())
    items, total, total_pages = paginate_query(q, page, page_size)
    return [_to_drive_read(d) for d in items], total, total_pages


def update_drive(
    db: Session, drive_id: int, payload: PlacementDriveUpdate, actor_id: int | None = None
) -> PlacementDriveRead:
    drive = db.query(PlacementDrive).filter(PlacementDrive.id == drive_id).first()
    if drive is None:
        raise NotFoundError(f"Placement drive id={drive_id} not found.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(drive, field, value)
    record_audit_log(db, user_id=actor_id, action="DRIVE_UPDATED", resource_type="placement_drive", resource_id=drive.id)
    db.commit()
    drive = db.query(PlacementDrive).options(joinedload(PlacementDrive.company)).filter(PlacementDrive.id == drive.id).one()
    return _to_drive_read(drive)


def _to_application_read(app_obj: Application) -> ApplicationRead:
    return ApplicationRead(
        id=app_obj.id,
        student_id=app_obj.student_id,
        drive_id=app_obj.drive_id,
        student_name=app_obj.student.full_name if app_obj.student else None,
        registration_number=app_obj.student.registration_number if app_obj.student else None,
        drive_title=app_obj.drive.drive_title if app_obj.drive else None,
        company_name=app_obj.drive.company.name if app_obj.drive and app_obj.drive.company else None,
        job_role=app_obj.drive.job_role if app_obj.drive else None,
        status=app_obj.status,
        applied_at=app_obj.applied_at,
        updated_at=app_obj.updated_at,
        remarks=app_obj.remarks,
        is_demo=app_obj.is_demo,
    )


def create_application(
    db: Session,
    payload: ApplicationCreate,
    actor_id: int | None = None,
    *,
    enforce_eligibility: bool = True,
) -> ApplicationRead:
    student = db.query(Student).options(joinedload(Student.branch)).filter(Student.id == payload.student_id).first()
    if student is None:
        raise NotFoundError(f"Student id={payload.student_id} not found.")

    drive = db.query(PlacementDrive).options(joinedload(PlacementDrive.company)).filter(PlacementDrive.id == payload.drive_id).first()
    if drive is None:
        raise NotFoundError(f"Placement drive id={payload.drive_id} not found.")

    if db.query(Application).filter(Application.student_id == payload.student_id, Application.drive_id == payload.drive_id).first():
        raise ConflictError("Student has already applied to this placement drive.")

    if enforce_eligibility:
        if not student.is_eligible:
            raise ValidationAppError("Student is currently marked ineligible for placement drives.")
        if student.current_cgpa < drive.min_cgpa:
            raise ValidationAppError(
                f"Student CGPA ({student.current_cgpa}) is below drive minimum ({drive.min_cgpa})."
            )
        if student.active_backlogs > drive.max_backlogs:
            raise ValidationAppError(
                f"Student active backlogs ({student.active_backlogs}) exceed drive maximum ({drive.max_backlogs})."
            )
        if drive.eligible_branches:
            allowed_branches = {b.strip().upper() for b in drive.eligible_branches.split(",") if b.strip()}
            if allowed_branches and student.branch and student.branch.code.upper() not in allowed_branches:
                raise ValidationAppError(
                    f"Branch '{student.branch.code}' is not in eligible branches ({drive.eligible_branches})."
                )

    app_obj = Application(
        student_id=payload.student_id,
        drive_id=payload.drive_id,
        status=payload.status.value,
        remarks=payload.remarks,
        is_demo=payload.is_demo,
    )
    db.add(app_obj)
    db.flush()
    record_audit_log(
        db, user_id=actor_id, action="APPLICATION_CREATED", resource_type="application", resource_id=app_obj.id
    )
    db.commit()
    app_obj = (
        db.query(Application)
        .options(
            joinedload(Application.student),
            joinedload(Application.drive).joinedload(PlacementDrive.company),
        )
        .filter(Application.id == app_obj.id)
        .one()
    )
    return _to_application_read(app_obj)


def list_applications(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    student_id: int | None = None,
    drive_id: int | None = None,
    status: str | None = None,
) -> tuple[list[ApplicationRead], int, int]:
    q = db.query(Application).options(
        joinedload(Application.student),
        joinedload(Application.drive).joinedload(PlacementDrive.company),
    )
    if student_id is not None:
        q = q.filter(Application.student_id == student_id)
    if drive_id is not None:
        q = q.filter(Application.drive_id == drive_id)
    if status:
        q = q.filter(Application.status == status)
    q = q.order_by(Application.id.desc())
    items, total, total_pages = paginate_query(q, page, page_size)
    return [_to_application_read(a) for a in items], total, total_pages


def update_application_status(
    db: Session, application_id: int, payload: ApplicationStatusUpdate, actor_id: int | None = None
) -> ApplicationRead:
    app_obj = db.query(Application).filter(Application.id == application_id).first()
    if app_obj is None:
        raise NotFoundError(f"Application id={application_id} not found.")
    app_obj.status = payload.status.value
    if payload.remarks is not None:
        app_obj.remarks = payload.remarks

    # Note: Selected != Joined. Only mark student Placed upon offer acceptance / joining or explicit offer acceptance.
    if payload.status in {ApplicationStatus.OFFER_ACCEPTED, ApplicationStatus.JOINED}:
        student = db.query(Student).filter(Student.id == app_obj.student_id).first()
        if student:
            student.placement_status = "Placed"

    record_audit_log(
        db,
        user_id=actor_id,
        action="APPLICATION_STATUS_UPDATED",
        resource_type="application",
        resource_id=app_obj.id,
        details={"status": app_obj.status},
    )
    db.commit()
    app_obj = (
        db.query(Application)
        .options(
            joinedload(Application.student),
            joinedload(Application.drive).joinedload(PlacementDrive.company),
        )
        .filter(Application.id == app_obj.id)
        .one()
    )
    return _to_application_read(app_obj)


def add_interview_round(
    db: Session, application_id: int, payload: InterviewRoundCreate, actor_id: int | None = None
) -> InterviewRound:
    app_obj = db.query(Application).filter(Application.id == application_id).first()
    if app_obj is None:
        raise NotFoundError(f"Application id={application_id} not found.")
    existing = (
        db.query(InterviewRound)
        .filter(InterviewRound.application_id == application_id, InterviewRound.round_number == payload.round_number)
        .first()
    )
    if existing:
        raise ConflictError(f"Round number {payload.round_number} already exists for application {application_id}.")

    rnd = InterviewRound(application_id=application_id, **payload.model_dump())
    db.add(rnd)
    if app_obj.status in {ApplicationStatus.APPLIED.value, ApplicationStatus.SHORTLISTED.value}:
        app_obj.status = ApplicationStatus.INTERVIEWING.value
    db.flush()
    record_audit_log(
        db, user_id=actor_id, action="INTERVIEW_ROUND_ADDED", resource_type="interview_round", resource_id=rnd.id
    )
    db.commit()
    db.refresh(rnd)
    return rnd


def update_interview_round(
    db: Session, round_id: int, payload: InterviewRoundUpdate, actor_id: int | None = None
) -> InterviewRound:
    rnd = db.query(InterviewRound).filter(InterviewRound.id == round_id).first()
    if rnd is None:
        raise NotFoundError(f"Interview round id={round_id} not found.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(rnd, field, value)
    record_audit_log(
        db, user_id=actor_id, action="INTERVIEW_ROUND_UPDATED", resource_type="interview_round", resource_id=rnd.id
    )
    db.commit()
    db.refresh(rnd)
    return rnd


def list_interview_rounds(db: Session, application_id: int) -> list[InterviewRound]:
    if not db.query(Application).filter(Application.id == application_id).first():
        raise NotFoundError(f"Application id={application_id} not found.")
    return (
        db.query(InterviewRound)
        .filter(InterviewRound.application_id == application_id)
        .order_by(InterviewRound.round_number.asc())
        .all()
    )


def _to_offer_read(offer: PlacementOffer) -> OfferRead:
    app_obj = offer.application
    return OfferRead(
        id=offer.id,
        application_id=offer.application_id,
        offered_role=offer.offered_role,
        ctc_lpa=offer.ctc_lpa,
        base_salary_lpa=offer.base_salary_lpa,
        joining_location=offer.joining_location,
        offer_date=offer.offer_date,
        acceptance_deadline=offer.acceptance_deadline,
        offer_status=offer.offer_status,  # type: ignore[arg-type]
        joining_status=JoiningStatus(offer.joining_status),
        joining_date=offer.joining_date,
        remarks=offer.remarks,
        is_demo=offer.is_demo,
        student_id=app_obj.student_id if app_obj else None,
        student_name=app_obj.student.full_name if app_obj and app_obj.student else None,
        company_name=(
            app_obj.drive.company.name if app_obj and app_obj.drive and app_obj.drive.company else None
        ),
        created_at=offer.created_at,
        updated_at=offer.updated_at,
    )


def create_offer(db: Session, payload: OfferCreate, actor_id: int | None = None) -> OfferRead:
    app_obj = (
        db.query(Application)
        .options(
            joinedload(Application.student),
            joinedload(Application.drive).joinedload(PlacementDrive.company),
        )
        .filter(Application.id == payload.application_id)
        .first()
    )
    if app_obj is None:
        raise NotFoundError(f"Application id={payload.application_id} not found.")

    offer = PlacementOffer(
        application_id=payload.application_id,
        offered_role=payload.offered_role,
        ctc_lpa=payload.ctc_lpa,
        base_salary_lpa=payload.base_salary_lpa,
        joining_location=payload.joining_location,
        offer_date=payload.offer_date,
        acceptance_deadline=payload.acceptance_deadline,
        offer_status=payload.offer_status,
        joining_status=payload.joining_status.value,
        joining_date=payload.joining_date,
        remarks=payload.remarks,
        is_demo=payload.is_demo,
    )
    db.add(offer)
    app_obj.status = payload.offer_status
    if payload.offer_status in {ApplicationStatus.OFFER_ACCEPTED.value, ApplicationStatus.JOINED.value}:
        app_obj.student.placement_status = "Placed"

    db.flush()
    record_audit_log(db, user_id=actor_id, action="OFFER_CREATED", resource_type="placement_offer", resource_id=offer.id)
    db.commit()
    offer = (
        db.query(PlacementOffer)
        .options(
            joinedload(PlacementOffer.application).joinedload(Application.student),
            joinedload(PlacementOffer.application)
            .joinedload(Application.drive)
            .joinedload(PlacementDrive.company),
        )
        .filter(PlacementOffer.id == offer.id)
        .one()
    )
    return _to_offer_read(offer)


def update_offer(db: Session, offer_id: int, payload: OfferUpdate, actor_id: int | None = None) -> OfferRead:
    offer = (
        db.query(PlacementOffer)
        .options(
            joinedload(PlacementOffer.application).joinedload(Application.student),
            joinedload(PlacementOffer.application)
            .joinedload(Application.drive)
            .joinedload(PlacementDrive.company),
        )
        .filter(PlacementOffer.id == offer_id)
        .first()
    )
    if offer is None:
        raise NotFoundError(f"Offer id={offer_id} not found.")

    updates = payload.model_dump(exclude_unset=True)
    if "joining_status" in updates and isinstance(updates["joining_status"], JoiningStatus):
        updates["joining_status"] = updates["joining_status"].value

    for field, value in updates.items():
        setattr(offer, field, value)

    if offer.joining_status == JoiningStatus.JOINED.value:
        offer.offer_status = ApplicationStatus.JOINED.value
        offer.application.status = ApplicationStatus.JOINED.value
        offer.application.student.placement_status = "Placed"
    elif offer.offer_status == ApplicationStatus.OFFER_ACCEPTED.value:
        offer.application.status = ApplicationStatus.OFFER_ACCEPTED.value
        offer.application.student.placement_status = "Placed"
    elif offer.offer_status == ApplicationStatus.OFFER_REJECTED.value:
        offer.application.status = ApplicationStatus.OFFER_REJECTED.value

    record_audit_log(db, user_id=actor_id, action="OFFER_UPDATED", resource_type="placement_offer", resource_id=offer.id)
    db.commit()
    db.refresh(offer)
    return _to_offer_read(offer)


def list_offers(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    student_id: int | None = None,
    offer_status: str | None = None,
) -> tuple[list[OfferRead], int, int]:
    q = db.query(PlacementOffer).options(
        joinedload(PlacementOffer.application).joinedload(Application.student),
        joinedload(PlacementOffer.application)
        .joinedload(Application.drive)
        .joinedload(PlacementDrive.company),
    )
    if student_id is not None:
        q = q.join(PlacementOffer.application).filter(Application.student_id == student_id)
    if offer_status:
        q = q.filter(PlacementOffer.offer_status == offer_status)
    q = q.order_by(PlacementOffer.id.desc())
    items, total, total_pages = paginate_query(q, page, page_size)
    return [_to_offer_read(o) for o in items], total, total_pages
