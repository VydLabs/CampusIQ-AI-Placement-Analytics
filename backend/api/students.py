"""Branches, students, academic records, skills, projects, internships, certifications router."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.auth.dependencies import ensure_student_access, get_current_user, require_roles
from backend.schemas.common import PaginatedResponse
from backend.schemas.student import (
    AcademicRecordCreate,
    AcademicRecordRead,
    BranchCreate,
    BranchRead,
    CertificationCreate,
    CertificationRead,
    InternshipCreate,
    InternshipRead,
    ProjectCreate,
    ProjectRead,
    SkillCreate,
    SkillRead,
    StudentCreate,
    StudentRead,
    StudentSkillAssign,
    StudentSkillRead,
    StudentUpdate,
    StudentAccountLinkRequest,
)
from backend.services.student_service import (
    add_academic_record,
    add_certification,
    add_internship,
    add_project,
    assign_student_skill,
    create_branch,
    create_skill,
    create_student,
    delete_student,
    get_student_or_404,
    list_academic_records,
    list_branches,
    list_certifications,
    list_internships,
    list_projects,
    list_skills,
    list_student_skills,
    list_students,
    to_student_read,
    update_student,
    link_student_account,
)
from database.models import RoleName, User
from database.session import get_db

router = APIRouter(prefix="/api/v1", tags=["Students & Academics"])


# --- Branches ---
@router.post("/branches", response_model=BranchRead, status_code=status.HTTP_201_CREATED)
def api_create_branch(
    payload: BranchCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PLACEMENT_OFFICER)),
) -> BranchRead:
    return BranchRead.model_validate(create_branch(db, payload, actor_id=current_user.id))


@router.get("/branches", response_model=list[BranchRead])
def api_list_branches(
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> list[BranchRead]:
    return [BranchRead.model_validate(b) for b in list_branches(db)]


# --- Skills Catalog ---
@router.post("/skills", response_model=SkillRead, status_code=status.HTTP_201_CREATED)
def api_create_skill(
    payload: SkillCreate,
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PLACEMENT_OFFICER, RoleName.FACULTY)),
) -> SkillRead:
    return SkillRead.model_validate(create_skill(db, payload))


@router.get("/skills", response_model=list[SkillRead])
def api_list_skills(
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> list[SkillRead]:
    return [SkillRead.model_validate(s) for s in list_skills(db)]


# --- Students ---
@router.post("/students/{student_id}/link-account", response_model=StudentRead)
def api_link_student_account(
    student_id: int,
    payload: StudentAccountLinkRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(RoleName.ADMIN, RoleName.PLACEMENT_OFFICER)
    ),
) -> StudentRead:
    return link_student_account(
        db,
        student_id=student_id,
        user_id=payload.user_id,
        actor_id=current_user.id,
    )


@router.post("/students", response_model=StudentRead, status_code=status.HTTP_201_CREATED)
def api_create_student(
    payload: StudentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(RoleName.ADMIN, RoleName.PLACEMENT_OFFICER)
    ),
) -> StudentRead:
    return create_student(db, payload, actor_id=current_user.id)
def api_list_students(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    branch_id: int | None = Query(None, gt=0),
    graduation_year: int | None = Query(None, ge=2000, le=2100),
    placement_status: str | None = None,
    min_cgpa: float | None = Query(None, ge=0.0, le=10.0),
    q: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PaginatedResponse[StudentRead]:
    # Students only see their own profile, not peer records
    if current_user.role and current_user.role.name == RoleName.STUDENT.value:
        if current_user.student_profile is None:
            return PaginatedResponse(items=[], total=0, page=page, page_size=page_size, total_pages=0)
        own = to_student_read(get_student_or_404(db, current_user.student_profile.id))
        return PaginatedResponse(items=[own], total=1, page=1, page_size=page_size, total_pages=1)

    items, total, total_pages = list_students(
        db,
        page=page,
        page_size=page_size,
        branch_id=branch_id,
        graduation_year=graduation_year,
        placement_status=placement_status,
        min_cgpa=min_cgpa,
        query_text=q,
    )
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size, total_pages=total_pages)


@router.get("/students/{student_id}", response_model=StudentRead)
def api_get_student(
    student_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StudentRead:
    ensure_student_access(current_user, student_id)
    return to_student_read(get_student_or_404(db, student_id))


@router.patch("/students/{student_id}", response_model=StudentRead)
def api_update_student(
    student_id: int,
    payload: StudentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PLACEMENT_OFFICER, RoleName.FACULTY)),
) -> StudentRead:
    return update_student(db, student_id, payload, actor_id=current_user.id)


@router.delete("/students/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
def api_delete_student(
    student_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.ADMIN)),
) -> None:
    delete_student(db, student_id, actor_id=current_user.id)


# --- Academic Records ---
@router.post("/students/{student_id}/academics", response_model=AcademicRecordRead, status_code=status.HTTP_201_CREATED)
def api_add_academic_record(
    student_id: int,
    payload: AcademicRecordCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(RoleName.ADMIN, RoleName.PLACEMENT_OFFICER, RoleName.FACULTY)),
) -> AcademicRecordRead:
    return AcademicRecordRead.model_validate(add_academic_record(db, student_id, payload, actor_id=current_user.id))


@router.get("/students/{student_id}/academics", response_model=list[AcademicRecordRead])
def api_list_academic_records(
    student_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[AcademicRecordRead]:
    ensure_student_access(current_user, student_id)
    return [AcademicRecordRead.model_validate(r) for r in list_academic_records(db, student_id)]


# --- Student Skills ---
@router.post("/students/{student_id}/skills", response_model=StudentSkillRead, status_code=status.HTTP_201_CREATED)
def api_assign_student_skill(
    student_id: int,
    payload: StudentSkillAssign,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StudentSkillRead:
    ensure_student_access(current_user, student_id)
    return assign_student_skill(db, student_id, payload, actor_id=current_user.id)


@router.get("/students/{student_id}/skills", response_model=list[StudentSkillRead])
def api_list_student_skills(
    student_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[StudentSkillRead]:
    ensure_student_access(current_user, student_id)
    return list_student_skills(db, student_id)


# --- Projects ---
@router.post("/students/{student_id}/projects", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def api_add_project(
    student_id: int,
    payload: ProjectCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectRead:
    ensure_student_access(current_user, student_id)
    return ProjectRead.model_validate(add_project(db, student_id, payload))


@router.get("/students/{student_id}/projects", response_model=list[ProjectRead])
def api_list_projects(
    student_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ProjectRead]:
    ensure_student_access(current_user, student_id)
    return [ProjectRead.model_validate(p) for p in list_projects(db, student_id)]


# --- Internships ---
@router.post("/students/{student_id}/internships", response_model=InternshipRead, status_code=status.HTTP_201_CREATED)
def api_add_internship(
    student_id: int,
    payload: InternshipCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> InternshipRead:
    ensure_student_access(current_user, student_id)
    return InternshipRead.model_validate(add_internship(db, student_id, payload))


@router.get("/students/{student_id}/internships", response_model=list[InternshipRead])
def api_list_internships(
    student_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[InternshipRead]:
    ensure_student_access(current_user, student_id)
    return [InternshipRead.model_validate(i) for i in list_internships(db, student_id)]


# --- Certifications ---
@router.post("/students/{student_id}/certifications", response_model=CertificationRead, status_code=status.HTTP_201_CREATED)
def api_add_certification(
    student_id: int,
    payload: CertificationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CertificationRead:
    ensure_student_access(current_user, student_id)
    return CertificationRead.model_validate(add_certification(db, student_id, payload))


@router.get("/students/{student_id}/certifications", response_model=list[CertificationRead])
def api_list_certifications(
    student_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[CertificationRead]:
    ensure_student_access(current_user, student_id)
    return [CertificationRead.model_validate(c) for c in list_certifications(db, student_id)]
