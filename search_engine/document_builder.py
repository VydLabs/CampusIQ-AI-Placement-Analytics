"""Builds searchable profile documents and structured metadata from student records."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session, joinedload

from database.models import Application, PlacementDrive, Student, StudentSkill


def load_enriched_students(db: Session, student_ids: list[int] | None = None) -> list[Student]:
    """Load students with branch, skills, projects, internships, certifications, and offers/apps."""
    q = db.query(Student).options(
        joinedload(Student.branch),
        joinedload(Student.student_skills).joinedload(StudentSkill.skill),
        joinedload(Student.projects),
        joinedload(Student.internships),
        joinedload(Student.certifications),
        joinedload(Student.applications)
        .joinedload(Application.drive)
        .joinedload(PlacementDrive.company),
        joinedload(Student.applications).joinedload(Application.offers),
    )
    if student_ids is not None:
        if not student_ids:
            return []
        q = q.filter(Student.id.in_(student_ids))
    return q.order_by(Student.id.asc()).all()


def build_student_document(student: Student) -> tuple[str, dict[str, Any]]:
    """Build descriptive profile text and stable metadata for FAISS indexing."""
    branch_code = student.branch.code if student.branch else ""
    branch_name = student.branch.name if student.branch else ""
    skills = [link.skill.name for link in student.student_skills if link.skill]
    projects = [
        f"{p.title} ({p.domain or ''} | {p.tech_stack or ''}): {p.description or ''}"
        for p in student.projects
    ]
    internships = [
        f"{i.role_title} at {i.company_name} in {i.domain or ''} ({i.duration_months or 0} months): {i.description or ''}"
        for i in student.internships
    ]
    certs = [f"{c.title} by {c.issuing_organization} ({c.skill_area or ''})" for c in student.certifications]

    companies: list[str] = []
    roles: list[str] = []
    for app_obj in student.applications:
        if app_obj.drive:
            roles.append(app_obj.drive.job_role)
            if app_obj.drive.company:
                companies.append(app_obj.drive.company.name)
        for off in app_obj.offers:
            roles.append(off.offered_role)

    doc_text = "\n".join(
        [
            f"Student: {student.full_name} ({student.registration_number})",
            f"Branch: {branch_code} - {branch_name}, Graduation Year: {student.graduation_year}, Semester: {student.current_semester}",
            f"CGPA: {student.current_cgpa}, Backlogs: {student.active_backlogs}, Placement Status: {student.placement_status}, Eligible: {student.is_eligible}",
            f"Skills: {', '.join(skills) if skills else 'None listed'}",
            f"Internships: {'; '.join(internships) if internships else 'None'}",
            f"Projects: {'; '.join(projects) if projects else 'None'}",
            f"Certifications: {'; '.join(certs) if certs else 'None'}",
            f"Companies/Roles: {', '.join(sorted(set(companies + roles))) if (companies or roles) else 'None'}",
            f"Bio: {student.bio or ''}",
        ]
    ).strip()

    meta = {
        "student_id": student.id,
        "registration_number": student.registration_number,
        "full_name": student.full_name,
        "branch_code": branch_code,
        "graduation_year": student.graduation_year,
        "current_cgpa": student.current_cgpa,
        "placement_status": student.placement_status,
        "skills": skills,
        "is_demo": student.is_demo,
    }
    return doc_text, meta
