"""Student, branch, academic, skill, project, internship, and certification services."""

from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from backend.exceptions import ConflictError, NotFoundError
from backend.repositories.base import paginate_query, record_audit_log
from backend.schemas.student import (
    AcademicRecordCreate,
    BranchCreate,
    CertificationCreate,
    InternshipCreate,
    ProjectCreate,
    SkillCreate,
    StudentCreate,
    StudentRead,
    StudentSkillAssign,
    StudentSkillRead,
    StudentUpdate,
)
from database.models import (
    AcademicRecord,
    Branch,
    Certification,
    Internship,
    Project,
    Skill,
    Student,
    StudentSkill,
    User,
)


def to_student_read(student: Student) -> StudentRead:
    return StudentRead(
        id=student.id,
        user_id=student.user_id,
        branch_id=student.branch_id,
        branch_code=student.branch.code if student.branch else None,
        branch_name=student.branch.name if student.branch else None,
        registration_number=student.registration_number,
        full_name=student.full_name,
        email=student.email,
        phone=student.phone,
        graduation_year=student.graduation_year,
        current_semester=student.current_semester,
        current_cgpa=student.current_cgpa,
        active_backlogs=student.active_backlogs,
        ssc_percentage=student.ssc_percentage,
        hsc_percentage=student.hsc_percentage,
        placement_status=student.placement_status,
        is_eligible=student.is_eligible,
        is_demo=student.is_demo,
        bio=student.bio,
        created_at=student.created_at,
        updated_at=student.updated_at,
    )


def create_branch(db: Session, payload: BranchCreate, actor_id: int | None = None) -> Branch:
    code = payload.code.strip().upper()
    name = payload.name.strip()
    if db.query(Branch).filter((Branch.code == code) | (Branch.name == name)).first():
        raise ConflictError(f"Branch '{code}' or '{name}' already exists.")
    branch = Branch(code=code, name=name, degree=payload.degree.strip())
    db.add(branch)
    db.flush()
    record_audit_log(db, user_id=actor_id, action="BRANCH_CREATED", resource_type="branch", resource_id=branch.id)
    db.commit()
    db.refresh(branch)
    return branch


def list_branches(db: Session) -> list[Branch]:
    return db.query(Branch).order_by(Branch.code.asc()).all()


def create_student(db: Session, payload: StudentCreate, actor_id: int | None = None) -> StudentRead:
    branch = db.query(Branch).filter(Branch.id == payload.branch_id).first()
    if branch is None:
        raise NotFoundError(f"Branch id={payload.branch_id} not found.")

    if payload.user_id is not None:
        user = db.query(User).filter(User.id == payload.user_id).first()
        if user is None:
            raise NotFoundError(f"User id={payload.user_id} not found.")
        if db.query(Student).filter(Student.user_id == payload.user_id).first():
            raise ConflictError(f"User id={payload.user_id} is already linked to a student profile.")

    reg = payload.registration_number.strip().upper()
    email = payload.email.strip().lower()
    if db.query(Student).filter((Student.registration_number == reg) | (Student.email == email)).first():
        raise ConflictError("Student with this registration number or email already exists.")

    student = Student(
        branch_id=payload.branch_id,
        user_id=payload.user_id,
        registration_number=reg,
        full_name=payload.full_name.strip(),
        email=email,
        phone=payload.phone,
        graduation_year=payload.graduation_year,
        current_semester=payload.current_semester,
        current_cgpa=payload.current_cgpa,
        active_backlogs=payload.active_backlogs,
        ssc_percentage=payload.ssc_percentage,
        hsc_percentage=payload.hsc_percentage,
        placement_status=payload.placement_status,
        is_eligible=payload.is_eligible,
        is_demo=payload.is_demo,
        bio=payload.bio,
    )
    db.add(student)
    db.flush()
    record_audit_log(db, user_id=actor_id, action="STUDENT_CREATED", resource_type="student", resource_id=student.id)
    db.commit()
    student = db.query(Student).options(joinedload(Student.branch)).filter(Student.id == student.id).one()
    return to_student_read(student)


def get_student_or_404(db: Session, student_id: int) -> Student:
    student = db.query(Student).options(joinedload(Student.branch)).filter(Student.id == student_id).first()
    if student is None:
        raise NotFoundError(f"Student id={student_id} not found.")
    return student
def link_student_account(
    db: Session,
    student_id: int,
    user_id: int,
    actor_id: int,
) -> StudentRead:
    """Link a verified Student account to an existing student profile."""

    student = get_student_or_404(db, student_id)

    user = (
        db.query(User)
        .options(joinedload(User.role))
        .filter(User.id == user_id)
        .first()
    )

    if user is None:
        raise NotFoundError(f"User id={user_id} not found.")

    if user.role is None or user.role.name != "Student":
        raise ConflictError("Only Student accounts can be linked to student profiles.")

    if student.user_id is not None:
        raise ConflictError("This student profile is already linked to an account.")

    if user.student_profile is not None:
        raise ConflictError("This user account is already linked to another student profile.")

    if student.email.strip().lower() != user.email.strip().lower():
        raise ConflictError("The student profile email and account email do not match.")

    student.user_id = user.id

    record_audit_log(
        db,
        user_id=actor_id,
        action="STUDENT_ACCOUNT_LINKED",
        resource_type="student",
        resource_id=student.id,
        details={"linked_user_id": user.id},
    )

    db.commit()

    student = (
        db.query(Student)
        .options(joinedload(Student.branch))
        .filter(Student.id == student.id)
        .one()
    )

    return to_student_read(student)

def list_students(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    branch_id: int | None = None,
    graduation_year: int | None = None,
    placement_status: str | None = None,
    min_cgpa: float | None = None,
    query_text: str | None = None,
) -> tuple[list[StudentRead], int, int]:
    q = db.query(Student).options(joinedload(Student.branch))
    if branch_id is not None:
        q = q.filter(Student.branch_id == branch_id)
    if graduation_year is not None:
        q = q.filter(Student.graduation_year == graduation_year)
    if placement_status:
        q = q.filter(Student.placement_status == placement_status)
    if min_cgpa is not None:
        q = q.filter(Student.current_cgpa >= min_cgpa)
    if query_text:
        pattern = f"%{query_text.strip()}%"
        q = q.filter(
            (Student.full_name.ilike(pattern))
            | (Student.registration_number.ilike(pattern))
            | (Student.email.ilike(pattern))
        )
    q = q.order_by(Student.id.desc())
    items, total, total_pages = paginate_query(q, page, page_size)
    return [to_student_read(s) for s in items], total, total_pages


def update_student(
    db: Session,
    student_id: int,
    payload: StudentUpdate,
    actor_id: int | None = None,
) -> StudentRead:
    student = get_student_or_404(db, student_id)
    updates = payload.model_dump(exclude_unset=True)
    if "branch_id" in updates:
        if not db.query(Branch).filter(Branch.id == updates["branch_id"]).first():
            raise NotFoundError(f"Branch id={updates['branch_id']} not found.")
    for field, value in updates.items():
        setattr(student, field, value)
    record_audit_log(db, user_id=actor_id, action="STUDENT_UPDATED", resource_type="student", resource_id=student.id)
    db.commit()
    student = get_student_or_404(db, student_id)
    return to_student_read(student)


def delete_student(db: Session, student_id: int, actor_id: int | None = None) -> None:
    student = get_student_or_404(db, student_id)
    record_audit_log(db, user_id=actor_id, action="STUDENT_DELETED", resource_type="student", resource_id=student.id)
    db.delete(student)
    db.commit()


def add_academic_record(
    db: Session, student_id: int, payload: AcademicRecordCreate, actor_id: int | None = None
) -> AcademicRecord:
    get_student_or_404(db, student_id)
    existing = (
        db.query(AcademicRecord)
        .filter(AcademicRecord.student_id == student_id, AcademicRecord.semester == payload.semester)
        .first()
    )
    if existing:
        raise ConflictError(f"Academic record for student={student_id}, semester={payload.semester} already exists.")
    rec = AcademicRecord(student_id=student_id, **payload.model_dump())
    db.add(rec)
    db.flush()
    record_audit_log(
        db, user_id=actor_id, action="ACADEMIC_RECORD_ADDED", resource_type="academic_record", resource_id=rec.id
    )
    db.commit()
    db.refresh(rec)
    return rec


def list_academic_records(db: Session, student_id: int) -> list[AcademicRecord]:
    get_student_or_404(db, student_id)
    return (
        db.query(AcademicRecord)
        .filter(AcademicRecord.student_id == student_id)
        .order_by(AcademicRecord.semester.asc())
        .all()
    )


def create_skill(db: Session, payload: SkillCreate) -> Skill:
    name = payload.name.strip()
    existing = db.query(Skill).filter(func.lower(Skill.name) == name.lower()).first()
    if existing:
        raise ConflictError(f"Skill '{name}' already exists.")
    skill = Skill(name=name, category=payload.category)
    db.add(skill)
    db.commit()
    db.refresh(skill)
    return skill


def list_skills(db: Session) -> list[Skill]:
    return db.query(Skill).order_by(Skill.name.asc()).all()


def assign_student_skill(
    db: Session, student_id: int, payload: StudentSkillAssign, actor_id: int | None = None
) -> StudentSkillRead:
    get_student_or_404(db, student_id)
    name = payload.skill_name.strip()
    skill = db.query(Skill).filter(func.lower(Skill.name) == name.lower()).first()
    if skill is None:
        skill = Skill(name=name, category=payload.category)
        db.add(skill)
        db.flush()

    link = (
        db.query(StudentSkill)
        .filter(StudentSkill.student_id == student_id, StudentSkill.skill_id == skill.id)
        .first()
    )
    if link is None:
        link = StudentSkill(
            student_id=student_id,
            skill_id=skill.id,
            proficiency_level=payload.proficiency_level,
            years_experience=payload.years_experience,
        )
        db.add(link)
    else:
        link.proficiency_level = payload.proficiency_level
        link.years_experience = payload.years_experience

    db.flush()
    record_audit_log(
        db, user_id=actor_id, action="STUDENT_SKILL_ASSIGNED", resource_type="student_skill", resource_id=link.id
    )
    db.commit()
    db.refresh(link)
    return StudentSkillRead(
        id=link.id,
        student_id=link.student_id,
        skill_id=skill.id,
        skill_name=skill.name,
        category=skill.category,
        proficiency_level=link.proficiency_level,
        years_experience=link.years_experience,
    )


def list_student_skills(db: Session, student_id: int) -> list[StudentSkillRead]:
    get_student_or_404(db, student_id)
    links = (
        db.query(StudentSkill)
        .options(joinedload(StudentSkill.skill))
        .filter(StudentSkill.student_id == student_id)
        .all()
    )
    return [
        StudentSkillRead(
            id=l.id,
            student_id=l.student_id,
            skill_id=l.skill_id,
            skill_name=l.skill.name,
            category=l.skill.category,
            proficiency_level=l.proficiency_level,
            years_experience=l.years_experience,
        )
        for l in links
    ]


def add_project(db: Session, student_id: int, payload: ProjectCreate) -> Project:
    get_student_or_404(db, student_id)
    proj = Project(student_id=student_id, **payload.model_dump())
    db.add(proj)
    db.commit()
    db.refresh(proj)
    return proj


def list_projects(db: Session, student_id: int) -> list[Project]:
    get_student_or_404(db, student_id)
    return db.query(Project).filter(Project.student_id == student_id).order_by(Project.id.desc()).all()


def add_internship(db: Session, student_id: int, payload: InternshipCreate) -> Internship:
    get_student_or_404(db, student_id)
    internship = Internship(student_id=student_id, **payload.model_dump())
    db.add(internship)
    db.commit()
    db.refresh(internship)
    return internship


def list_internships(db: Session, student_id: int) -> list[Internship]:
    get_student_or_404(db, student_id)
    return db.query(Internship).filter(Internship.student_id == student_id).order_by(Internship.id.desc()).all()


def add_certification(db: Session, student_id: int, payload: CertificationCreate) -> Certification:
    get_student_or_404(db, student_id)
    cert = Certification(student_id=student_id, **payload.model_dump())
    db.add(cert)
    db.commit()
    db.refresh(cert)
    return cert


def list_certifications(db: Session, student_id: int) -> list[Certification]:
    get_student_or_404(db, student_id)
    return db.query(Certification).filter(Certification.student_id == student_id).order_by(Certification.id.desc()).all()
