"""Shared pytest fixtures for CampusIQ tests."""

from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

# Ensure test environment always has an ephemeral JWT secret before importing app config
os.environ.setdefault("JWT_SECRET_KEY", "pytest-ephemeral-signing-key-not-for-production-use")
os.environ.setdefault("APP_ENV", "test")

from backend.auth.bootstrap import ensure_roles  # noqa: E402
from backend.auth.security import create_access_token, hash_password  # noqa: E402
from backend.main import create_app  # noqa: E402
from database.models import Base, Branch, RoleName, Student, User  # noqa: E402
from database.session import create_db_engine, get_db  # noqa: E402


@pytest.fixture()
def db_session(tmp_path: Path) -> Generator[Session, None, None]:
    db_file = tmp_path / "test_campusiq.db"
    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)
    session = TestingSession()
    ensure_roles(session)
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def role_users(db_session: Session) -> dict[str, dict[str, object]]:
    roles = ensure_roles(db_session)
    branch = Branch(code="AIML", name="Artificial Intelligence & Machine Learning", degree="B.Tech")
    db_session.add(branch)
    db_session.flush()

    created: dict[str, dict[str, object]] = {}
    specs = [
        ("admin", "admin@campusiq.edu", "Admin User", RoleName.ADMIN.value),
        ("officer", "officer@campusiq.edu", "Placement Officer", RoleName.PLACEMENT_OFFICER.value),
        ("faculty", "faculty@campusiq.edu", "Faculty Member", RoleName.FACULTY.value),
        ("student1", "student1@campusiq.edu", "Student One", RoleName.STUDENT.value),
        ("student2", "student2@campusiq.edu", "Student Two", RoleName.STUDENT.value),
    ]
    for key, email, name, role_name in specs:
        user = User(
            email=email,
            full_name=name,
            password_hash=hash_password("TestPass!2026"),
            role_id=roles[role_name].id,
            is_active=True,
            is_demo=True,
        )
        db_session.add(user)
        db_session.flush()
        token = create_access_token(subject=email, role=role_name, user_id=user.id)
        entry: dict[str, object] = {
            "user": user,
            "token": token,
            "headers": {"Authorization": f"Bearer {token}"},
        }
        if key in {"student1", "student2"}:
            reg = "2026AIML001" if key == "student1" else "2026AIML002"
            st = Student(
                user_id=user.id,
                branch_id=branch.id,
                registration_number=reg,
                full_name=name,
                email=email,
                graduation_year=2026,
                current_semester=8,
                current_cgpa=8.6 if key == "student1" else 7.2,
                active_backlogs=0,
                is_demo=True,
            )
            db_session.add(st)
            db_session.flush()
            entry["student"] = st
        created[key] = entry

    db_session.commit()
    created["branch"] = {"obj": branch}
    return created
