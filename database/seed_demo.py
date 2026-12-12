"""Explicit synthetic demonstration data seeder for CampusIQ.

All records inserted by this script are explicitly marked `is_demo=True` and
kept strictly separate from the Hugging Face ML dataset (`surya5678/Campus_Recruitment_CSV`).
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

CAMPUSIQ_ROOT = Path(__file__).resolve().parents[1]
if str(CAMPUSIQ_ROOT) not in sys.path:
    sys.path.insert(0, str(CAMPUSIQ_ROOT))

from backend.auth.bootstrap import ensure_roles  # noqa: E402
from database.models import (  # noqa: E402
    AcademicRecord,
    Application,
    ApplicationStatus,
    Branch,
    Certification,
    Company,
    Internship,
    InterviewRound,
    JoiningStatus,
    PlacementDrive,
    PlacementOffer,
    Project,
    Skill,
    Student,
    StudentSkill,
)
from database.session import SessionLocal  # noqa: E402


def seed_demo_data() -> dict[str, int]:
    """Insert labeled synthetic demo records idempotently."""
    with SessionLocal() as db:
        ensure_roles(db)

        branches_spec = [
            ("AIML", "Artificial Intelligence & Machine Learning", "B.Tech"),
            ("CSE", "Computer Science & Engineering", "B.Tech"),
            ("ECE", "Electronics & Communication Engineering", "B.Tech"),
            ("DS", "Data Science & Engineering", "B.Tech"),
        ]
        branches: dict[str, Branch] = {}
        for code, name, deg in branches_spec:
            b = db.query(Branch).filter(Branch.code == code).first()
            if b is None:
                b = Branch(code=code, name=name, degree=deg)
                db.add(b)
                db.flush()
            branches[code] = b

        skills_spec = [
            ("Python", "Programming"),
            ("SQL", "Database"),
            ("Machine Learning", "AI/ML"),
            ("FastAPI", "Backend"),
            ("Data Analytics", "Analytics"),
            ("React", "Frontend"),
            ("Docker", "DevOps"),
            ("Java", "Programming"),
        ]
        skills: dict[str, Skill] = {}
        for sname, scat in skills_spec:
            sk = db.query(Skill).filter(Skill.name == sname).first()
            if sk is None:
                sk = Skill(name=sname, category=scat)
                db.add(sk)
                db.flush()
            skills[sname] = sk

        students_spec = [
            ("DEMO-2026-001", "Aarav Mehta [DEMO]", "aarav.demo@campusiq.edu", "AIML", 2026, 8.95, 0, "Placed", True, ["Python", "SQL", "Machine Learning", "FastAPI"], ("DataPulse AI", "ML Engineering Intern", "Data Analytics", 6.0)),
            ("DEMO-2026-002", "Diya Nair [DEMO]", "diya.demo@campusiq.edu", "AIML", 2026, 8.42, 0, "Unplaced", True, ["Python", "SQL", "Machine Learning"], ("InsightWorks", "Data Science Intern", "Data Analytics", 3.0)),
            ("DEMO-2026-003", "Rohan Kulkarni [DEMO]", "rohan.demo@campusiq.edu", "CSE", 2026, 9.10, 0, "Placed", True, ["Python", "FastAPI", "Docker", "SQL"], ("CloudNova", "Backend Intern", "Cloud", 4.0)),
            ("DEMO-2026-004", "Sneha Verma [DEMO]", "sneha.demo@campusiq.edu", "CSE", 2026, 7.65, 0, "Unplaced", True, ["Java", "SQL", "React"], None),
            ("DEMO-2026-005", "Karthik Iyer [DEMO]", "karthik.demo@campusiq.edu", "DS", 2026, 8.60, 0, "Placed", True, ["Python", "SQL", "Data Analytics"], ("QuantMetrics", "Data Analytics Intern", "Data Analytics", 5.0)),
            ("DEMO-2026-006", "Meera Joshi [DEMO]", "meera.demo@campusiq.edu", "ECE", 2026, 7.10, 1, "Ineligible", False, ["Python", "React"], None),
            ("DEMO-2025-007", "Vikram Desai [DEMO]", "vikram.demo@campusiq.edu", "CSE", 2025, 8.78, 0, "Placed", True, ["Python", "Docker", "FastAPI"], ("FinStack", "Software Intern", "FinTech", 6.0)),
            ("DEMO-2026-008", "Ishita Sharma [DEMO]", "ishita.demo@campusiq.edu", "AIML", 2026, 8.15, 0, "Unplaced", True, ["Python", "SQL", "Data Analytics", "Machine Learning"], ("Analytica", "Data Analyst Intern", "Data Analytics", 3.0)),
        ]

        students: dict[str, Student] = {}
        created_students = 0
        for reg, name, email, bcode, grad_yr, cgpa, backlogs, pstat, elig, sk_names, intern in students_spec:
            st = db.query(Student).filter(Student.registration_number == reg).first()
            if st is None:
                st = Student(
                    branch_id=branches[bcode].id,
                    registration_number=reg,
                    full_name=name,
                    email=email,
                    graduation_year=grad_yr,
                    current_semester=8,
                    current_cgpa=cgpa,
                    active_backlogs=backlogs,
                    ssc_percentage=86.0,
                    hsc_percentage=84.0,
                    placement_status=pstat,
                    is_eligible=elig,
                    is_demo=True,
                    bio=f"[DEMO] {bcode} student specializing in {', '.join(sk_names)}.",
                )
                db.add(st)
                db.flush()
                created_students += 1

                db.add(
                    AcademicRecord(
                        student_id=st.id,
                        semester=7,
                        sgpa=min(10.0, cgpa + 0.1),
                        cgpa=cgpa,
                        backlogs=backlogs,
                        credits_earned=24,
                        academic_year="2025-26",
                    )
                )
                for sk_n in sk_names:
                    db.add(
                        StudentSkill(
                            student_id=st.id,
                            skill_id=skills[sk_n].id,
                            proficiency_level="Advanced",
                            years_experience=1.5,
                        )
                    )
                db.add(
                    Project(
                        student_id=st.id,
                        title=f"[DEMO] Capstone {sk_names[0]} System",
                        domain=sk_names[-1],
                        tech_stack=", ".join(sk_names),
                        description=f"End-to-end academic project built with {', '.join(sk_names)}.",
                    )
                )
                db.add(
                    Certification(
                        student_id=st.id,
                        title=f"[DEMO] Applied {sk_names[0]} Certificate",
                        issuing_organization="CampusIQ Academy",
                        skill_area=sk_names[0],
                    )
                )
                if intern:
                    comp_n, role_t, dom, dur = intern
                    db.add(
                        Internship(
                            student_id=st.id,
                            company_name=comp_n,
                            role_title=role_t,
                            domain=dom,
                            duration_months=dur,
                            stipend_monthly=20000.0,
                            description=f"Completed {int(dur)}-month internship in {dom} using {', '.join(sk_names[:2])}.",
                        )
                    )
            students[reg] = st

        companies_spec = [
            ("NovaTech Systems [DEMO]", "Software & Cloud", "Dream", "Bengaluru"),
            ("QuantEdge Analytics [DEMO]", "Data & AI", "Tier 1", "Hyderabad"),
            ("CoreGrid Engineering [DEMO]", "Enterprise IT", "Tier 2", "Pune"),
        ]
        companies: dict[str, Company] = {}
        for cname, ind, tier, loc in companies_spec:
            comp = db.query(Company).filter(Company.name == cname).first()
            if comp is None:
                comp = Company(name=cname, industry=ind, tier=tier, location=loc, is_demo=True)
                db.add(comp)
                db.flush()
            companies[cname] = comp

        drives_spec = [
            ("NovaTech Systems [DEMO]", "NovaTech SDE Drive 2026 [DEMO]", "Software Engineer", "2025-26", 8.0, 0, "CSE,AIML,DS", 14.0, 18.0),
            ("QuantEdge Analytics [DEMO]", "QuantEdge Data Analyst Drive [DEMO]", "Data Analyst", "2025-26", 7.5, 0, "AIML,DS,CSE", 10.0, 12.5),
        ]
        drives: dict[str, PlacementDrive] = {}
        for cname, dtitle, role, ayr, min_c, max_b, branches_csv, pmin, pmax in drives_spec:
            drv = db.query(PlacementDrive).filter(PlacementDrive.drive_title == dtitle).first()
            if drv is None:
                drv = PlacementDrive(
                    company_id=companies[cname].id,
                    drive_title=dtitle,
                    job_role=role,
                    academic_year=ayr,
                    drive_date=date(2026, 3, 15),
                    min_cgpa=min_c,
                    max_backlogs=max_b,
                    eligible_branches=branches_csv,
                    package_lpa_min=pmin,
                    package_lpa_max=pmax,
                    job_location="Bengaluru",
                    status="Open",
                    is_demo=True,
                )
                db.add(drv)
                db.flush()
            drives[dtitle] = drv

        apps_spec = [
            ("DEMO-2026-001", "NovaTech SDE Drive 2026 [DEMO]", ApplicationStatus.JOINED.value, 16.5, JoiningStatus.JOINED.value),
            ("DEMO-2026-003", "NovaTech SDE Drive 2026 [DEMO]", ApplicationStatus.OFFER_ACCEPTED.value, 15.0, JoiningStatus.CONFIRMED.value),
            ("DEMO-2026-005", "QuantEdge Data Analyst Drive [DEMO]", ApplicationStatus.JOINED.value, 11.5, JoiningStatus.JOINED.value),
            ("DEMO-2025-007", "NovaTech SDE Drive 2026 [DEMO]", ApplicationStatus.JOINED.value, 14.2, JoiningStatus.JOINED.value),
            ("DEMO-2026-002", "QuantEdge Data Analyst Drive [DEMO]", ApplicationStatus.INTERVIEWING.value, None, None),
            ("DEMO-2026-008", "QuantEdge Data Analyst Drive [DEMO]", ApplicationStatus.SHORTLISTED.value, None, None),
        ]
        for reg, dtitle, astatus, ctc, jstatus in apps_spec:
            st = students[reg]
            drv = drives[dtitle]
            app_obj = (
                db.query(Application)
                .filter(Application.student_id == st.id, Application.drive_id == drv.id)
                .first()
            )
            if app_obj is None:
                app_obj = Application(
                    student_id=st.id,
                    drive_id=drv.id,
                    status=astatus,
                    is_demo=True,
                )
                db.add(app_obj)
                db.flush()
                db.add(
                    InterviewRound(
                        application_id=app_obj.id,
                        round_number=1,
                        round_name="Technical Screening",
                        status="Passed" if ctc else "Scheduled",
                        score=87.0 if ctc else None,
                    )
                )
                if ctc is not None:
                    db.add(
                        PlacementOffer(
                            application_id=app_obj.id,
                            offered_role=drv.job_role,
                            ctc_lpa=ctc,
                            base_salary_lpa=round(ctc * 0.85, 2),
                            offer_date=date(2026, 4, 1),
                            offer_status=astatus,
                            joining_status=jstatus or JoiningStatus.PENDING.value,
                            is_demo=True,
                        )
                    )

        db.commit()
        return {"students_added": created_students, "total_demo_students": len(students_spec)}


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed explicitly labeled synthetic demo data for CampusIQ.")
    parser.parse_args()
    summary = seed_demo_data()
    print(f"[OK] Synthetic demo data ready: {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
