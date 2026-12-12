"""Tests for Alembic migrations, pre-existing table safety, and ORM relationships."""

from __future__ import annotations

import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from database.models import (
    AcademicRecord,
    Application,
    ApplicationStatus,
    Branch,
    Company,
    InterviewRound,
    JoiningStatus,
    PlacementDrive,
    PlacementOffer,
    Skill,
    Student,
    StudentSkill,
)


def test_alembic_migration_is_non_destructive_on_preexisting_tables(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "existing_campusiq.db"
    db_url = f"sqlite:///{db_path.as_posix()}"

    # Simulate an existing campusiq_db with pre-populated branches & students tables
    engine = create_engine(db_url)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE branches (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code VARCHAR(20) NOT NULL UNIQUE,
                    name VARCHAR(150) NOT NULL UNIQUE,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL
                )
                """
            )
        )
        conn.execute(
            text("INSERT INTO branches (code, name) VALUES ('CSE', 'Computer Science & Engineering')")
        )
        conn.execute(
            text(
                """
                CREATE TABLE students (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    branch_id INTEGER NOT NULL REFERENCES branches(id),
                    registration_number VARCHAR(50) NOT NULL UNIQUE,
                    full_name VARCHAR(150) NOT NULL,
                    email VARCHAR(255) NOT NULL UNIQUE,
                    graduation_year INTEGER NOT NULL,
                    current_cgpa FLOAT NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO students (branch_id, registration_number, full_name, email, graduation_year, current_cgpa)
                VALUES (1, 'PRE001', 'Existing Student', 'existing@campus.edu', 2026, 8.9)
                """
            )
        )
    engine.dispose()

    monkeypatch.setenv("ALEMBIC_DATABASE_URL", db_url)
    campusiq_root = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(campusiq_root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(campusiq_root / "database" / "migrations"))
    command.upgrade(alembic_cfg, "head")

    verify_engine = create_engine(db_url)
    inspector = inspect(verify_engine)
    tables = set(inspector.get_table_names())
    expected = {
        "roles",
        "users",
        "branches",
        "students",
        "academic_records",
        "skills",
        "student_skills",
        "projects",
        "internships",
        "certifications",
        "companies",
        "placement_drives",
        "applications",
        "interview_rounds",
        "placement_offers",
        "audit_logs",
    }
    assert expected.issubset(tables)

    with verify_engine.connect() as conn:
        row = conn.execute(
            text("SELECT registration_number, full_name FROM students WHERE registration_number = 'PRE001'")
        ).fetchone()
        assert row is not None
        assert row[1] == "Existing Student"
        role_count = conn.execute(text("SELECT COUNT(*) FROM roles")).scalar_one()
        assert role_count == 4
    verify_engine.dispose()


def test_alembic_migration_aligns_legacy_mysql_style_pk_columns(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "legacy_mysql_style.db"
    db_url = f"sqlite:///{db_path.as_posix()}"

    engine = create_engine(db_url)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE branches (
                    branch_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    branch_name VARCHAR(100) NOT NULL,
                    branch_code VARCHAR(20) NOT NULL UNIQUE
                )
                """
            )
        )
        conn.execute(
            text("INSERT INTO branches (branch_name, branch_code) VALUES ('Computer Science', 'CSE')")
        )
        conn.execute(
            text(
                """
                CREATE TABLE students (
                    student_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    registration_number VARCHAR(30) NOT NULL UNIQUE,
                    full_name VARCHAR(150) NOT NULL,
                    email VARCHAR(150) UNIQUE,
                    phone VARCHAR(20),
                    degree VARCHAR(100) NOT NULL,
                    branch_id INTEGER NOT NULL REFERENCES branches(branch_id),
                    graduation_year INTEGER,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO students (registration_number, full_name, email, degree, branch_id, graduation_year)
                VALUES ('LEG001', 'Legacy Student', 'legacy@campusiq.edu', 'B.Tech', 1, 2026)
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE academic_records (
                    record_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_id INTEGER NOT NULL REFERENCES students(student_id),
                    academic_year VARCHAR(9) NOT NULL,
                    semester INTEGER NOT NULL,
                    cgpa FLOAT,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO academic_records (student_id, academic_year, semester, cgpa)
                VALUES (1, '2025-26', 6, 8.6)
                """
            )
        )
    engine.dispose()

    monkeypatch.setenv("ALEMBIC_DATABASE_URL", db_url)
    campusiq_root = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(campusiq_root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(campusiq_root / "database" / "migrations"))
    command.upgrade(alembic_cfg, "head")

    verify_engine = create_engine(db_url)
    insp = inspect(verify_engine)
    assert "id" in {c["name"] for c in insp.get_columns("branches")}
    assert "code" in {c["name"] for c in insp.get_columns("branches")}
    assert "id" in {c["name"] for c in insp.get_columns("students")}
    assert "current_cgpa" in {c["name"] for c in insp.get_columns("students")}
    assert "id" in {c["name"] for c in insp.get_columns("academic_records")}
    assert "sgpa" in {c["name"] for c in insp.get_columns("academic_records")}

    with verify_engine.connect() as conn:
        student_row = conn.execute(
            text("SELECT id, registration_number, full_name FROM students WHERE registration_number = 'LEG001'")
        ).fetchone()
        assert student_row is not None and student_row[2] == "Legacy Student"
        acad_row = conn.execute(text("SELECT id, student_id, cgpa FROM academic_records")).fetchone()
        assert acad_row is not None and acad_row[2] == 8.6
    verify_engine.dispose()


def test_orm_relationships_and_selected_vs_joined_distinction(db_session: Session) -> None:
    branch = Branch(code="ECE", name="Electronics & Communication", degree="B.Tech")
    db_session.add(branch)
    db_session.flush()

    student = Student(
        branch_id=branch.id,
        registration_number="2026ECE010",
        full_name="Ananya Rao",
        email="ananya@campus.edu",
        graduation_year=2026,
        current_cgpa=8.75,
        active_backlogs=0,
    )
    db_session.add(student)
    db_session.flush()

    db_session.add(AcademicRecord(student_id=student.id, semester=6, sgpa=8.9, cgpa=8.75, backlogs=0))
    skill = Skill(name="Python", category="Programming")
    db_session.add(skill)
    db_session.flush()
    db_session.add(StudentSkill(student_id=student.id, skill_id=skill.id, proficiency_level="Advanced"))

    company = Company(name="DataForge Labs", industry="Analytics", tier="Tier 1")
    db_session.add(company)
    db_session.flush()

    drive = PlacementDrive(
        company_id=company.id,
        drive_title="Data Analyst Campus Drive 2026",
        job_role="Data Analyst",
        academic_year="2025-26",
        min_cgpa=7.5,
        max_backlogs=0,
        eligible_branches="CSE,ECE",
    )
    db_session.add(drive)
    db_session.flush()

    application = Application(
        student_id=student.id,
        drive_id=drive.id,
        status=ApplicationStatus.SELECTED.value,
    )
    db_session.add(application)
    db_session.flush()

    db_session.add(
        InterviewRound(
            application_id=application.id,
            round_number=1,
            round_name="Technical Interview",
            status="Passed",
            score=91.0,
        )
    )
    offer = PlacementOffer(
        application_id=application.id,
        offered_role="Data Analyst",
        ctc_lpa=10.5,
        offer_status=ApplicationStatus.OFFER_RECEIVED.value,
        joining_status=JoiningStatus.PENDING.value,
    )
    db_session.add(offer)
    db_session.commit()

    # Selected / Offer received != Joined
    assert application.status == "Selected"
    assert offer.joining_status == "Pending"
    assert student.placement_status == "Unplaced"
    assert len(student.academic_records) == 1
    assert len(application.interview_rounds) == 1
    assert len(application.offers) == 1
