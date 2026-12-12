"""Tests for structured, semantic, hybrid student search, re-indexing, and RBAC."""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from database.models import Branch, Internship, Skill, Student, StudentSkill
from search_engine.hybrid_search import StudentSearchEngine


class DeterministicTestEmbedder:
    """Fast deterministic bag-of-words hashed embedder for offline unit tests."""

    dimension = 32

    def encode(self, texts: list[str]) -> np.ndarray:
        vecs = np.zeros((len(texts), self.dimension), dtype="float32")
        for row_i, text in enumerate(texts):
            for tok in text.lower().replace(",", " ").split():
                idx = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16) % self.dimension
                vecs[row_i, idx] += 1.0
            norm = np.linalg.norm(vecs[row_i])
            if norm > 0:
                vecs[row_i] /= norm
        return vecs


def _seed_search_students(db: Session) -> None:
    aiml = db.query(Branch).filter(Branch.code == "AIML").first()
    cse = Branch(code="CSE", name="Computer Science", degree="B.Tech")
    db.add(cse)
    db.flush()

    py = Skill(name="Python", category="Programming")
    sql = Skill(name="SQL", category="Database")
    ml = Skill(name="Machine Learning", category="AI")
    db.add_all([py, sql, ml])
    db.flush()

    st_a = Student(
        branch_id=aiml.id,
        registration_number="2026AIML101",
        full_name="Aarav Data",
        email="aarav.data@campusiq.edu",
        graduation_year=2026,
        current_semester=8,
        current_cgpa=8.7,
        active_backlogs=0,
        placement_status="Unplaced",
        is_eligible=True,
        bio="Python and SQL data analytics specialist",
        is_demo=True,
    )
    st_b = Student(
        branch_id=cse.id,
        registration_number="2026CSE102",
        full_name="Riya LowCGPA",
        email="riya.low@campusiq.edu",
        graduation_year=2026,
        current_semester=8,
        current_cgpa=6.9,
        active_backlogs=0,
        placement_status="Unplaced",
        is_eligible=True,
        bio="Python SQL Machine Learning Data Analytics",
        is_demo=True,
    )
    db.add_all([st_a, st_b])
    db.flush()

    for st in (st_a, st_b):
        db.add(StudentSkill(student_id=st.id, skill_id=py.id, proficiency_level="Advanced"))
        db.add(StudentSkill(student_id=st.id, skill_id=sql.id, proficiency_level="Advanced"))

    db.add(
        Internship(
            student_id=st_a.id,
            company_name="DataWorks",
            role_title="Data Analytics Intern",
            domain="Data Analytics",
            duration_months=3.0,
            description="Python SQL dashboards",
        )
    )
    db.commit()


def test_hybrid_search_enforces_hard_filters_and_authorization(
    client: TestClient, db_session: Session, role_users: dict, tmp_path: Path
) -> None:
    _seed_search_students(db_session)
    engine = StudentSearchEngine(index_dir=tmp_path / "faiss", embedder=DeterministicTestEmbedder())
    rebuild_meta = engine.rebuild_index(db_session)
    assert rebuild_meta["indexed_students"] == 4

    from backend.api import search as search_router

    client.app.dependency_overrides[search_router.get_search_engine] = lambda: engine
    try:
        officer_h = role_users["officer"]["headers"]
        s1_h = role_users["student1"]["headers"]
        s1_id = role_users["student1"]["student"].id

        # Hybrid search: AIML + CGPA >= 8.0 + Python + SQL + internship query
        resp = client.post(
            "/api/v1/search/students",
            headers=officer_h,
            json={
                "query": "Python SQL data analytics internship",
                "mode": "hybrid",
                "branch": "AIML",
                "min_cgpa": 8.0,
                "skills": ["Python", "SQL"],
                "has_internship": True,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["items"][0]["registration_number"] == "2026AIML101"
        assert "Python" in data["items"][0]["matching_skills"]

        # Semantic similarity must NOT override min_cgpa=8.5 for Riya (6.9)
        resp_cse = client.post(
            "/api/v1/search/students",
            headers=officer_h,
            json={
                "query": "Python SQL Machine Learning Data Analytics",
                "mode": "hybrid",
                "branch": "CSE",
                "min_cgpa": 8.5,
            },
        )
        assert resp_cse.status_code == 200
        assert resp_cse.json()["total"] == 0

        # Student role cannot discover peer records
        resp_student = client.post(
            "/api/v1/search/students",
            headers=s1_h,
            json={"query": "Python", "mode": "hybrid"},
        )
        assert resp_student.status_code == 200
        assert all(item["student_id"] == s1_id for item in resp_student.json()["items"])
    finally:
        client.app.dependency_overrides.pop(search_router.get_search_engine, None)
