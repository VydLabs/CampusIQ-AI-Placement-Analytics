"""End-to-end journey test covering all Prompt 8 user workflows."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from llm.rag_service import InstitutionalRAGService
from ml.ingest import clean_dataframe
from ml.predict import PlacementPredictor
from ml.train import train_and_evaluate
from search_engine.hybrid_search import StudentSearchEngine
from tests.test_agents_and_reports import RoutingStubLLMService
from tests.test_llm_and_rag import _make_sample_docx_bytes
from tests.test_ml_pipeline import _make_synthetic_ml_split
from tests.test_search_engine import DeterministicTestEmbedder


def test_complete_end_to_end_placement_and_ai_journey(
    client: TestClient, db_session: Session, role_users: dict, tmp_path: Path
) -> None:
    # 1. Login as Placement Officer
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "officer@campusiq.edu", "password": "TestPass!2026"},
    )
    assert login_resp.status_code == 200
    headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}
    branch_id = role_users["branch"]["obj"].id

    # 2. Create student profile + academic details + skill
    st_resp = client.post(
        "/api/v1/students",
        headers=headers,
        json={
            "branch_id": branch_id,
            "registration_number": "2026AIML777",
            "full_name": "E2E Candidate",
            "email": "e2e.candidate@campusiq.edu",
            "graduation_year": 2026,
            "current_cgpa": 8.85,
            "active_backlogs": 0,
            "is_demo": True,
        },
    )
    assert st_resp.status_code == 201
    sid = st_resp.json()["id"]

    assert (
        client.post(
            f"/api/v1/students/{sid}/academics",
            headers=headers,
            json={"semester": 7, "sgpa": 9.0, "cgpa": 8.85, "backlogs": 0},
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/students/{sid}/skills",
            headers=headers,
            json={"skill_name": "Python", "proficiency_level": "Advanced"},
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/students/{sid}/skills",
            headers=headers,
            json={"skill_name": "SQL", "proficiency_level": "Advanced"},
        ).status_code
        == 201
    )

    # 3. Add company & drive, register application, record interview & offer
    comp = client.post("/api/v1/companies", headers=headers, json={"name": "E2E Tech", "is_demo": True}).json()
    drive = client.post(
        "/api/v1/drives",
        headers=headers,
        json={
            "company_id": comp["id"],
            "drive_title": "E2E AI Drive",
            "job_role": "AI Engineer",
            "academic_year": "2025-26",
            "min_cgpa": 8.0,
            "eligible_branches": "AIML",
            "is_demo": True,
        },
    ).json()
    app_obj = client.post(
        "/api/v1/applications",
        headers=headers,
        json={"student_id": sid, "drive_id": drive["id"], "is_demo": True},
    ).json()
    assert (
        client.post(
            f"/api/v1/applications/{app_obj['id']}/interviews",
            headers=headers,
            json={"round_number": 1, "round_name": "ML System Design", "status": "Passed", "score": 92.0},
        ).status_code
        == 201
    )
    offer = client.post(
        "/api/v1/offers",
        headers=headers,
        json={
            "application_id": app_obj["id"],
            "offered_role": "AI Engineer",
            "ctc_lpa": 16.0,
            "offer_status": "Joined",
            "joining_status": "Joined",
            "is_demo": True,
        },
    )
    assert offer.status_code == 201

    # 4. View placement analytics
    ana = client.get("/api/v1/analytics/overview", headers=headers)
    assert ana.status_code == 200
    assert ana.json()["kpis"]["highest_salary_lpa"] == 16.0

    # 5. Wire offline embedder/ML/LLM for Search, Prediction, RAG, Agents & Reports
    embedder = DeterministicTestEmbedder()
    search_eng = StudentSearchEngine(index_dir=tmp_path / "search", embedder=embedder)
    search_eng.rebuild_index(db_session)

    stub_llm = RoutingStubLLMService()
    rag = InstitutionalRAGService(
        upload_dir=tmp_path / "uploads",
        index_dir=tmp_path / "rag",
        embedder=embedder,
        llm_service=stub_llm,
    )

    proc_dir = tmp_path / "proc"
    model_dir = tmp_path / "models"
    proc_dir.mkdir()
    for sp, n, seed in [("train", 120, 1), ("validation", 40, 2), ("test", 40, 3)]:
        clean_dataframe(_make_synthetic_ml_split(n, seed)).to_csv(proc_dir / f"{sp}.csv", index=False)
    train_and_evaluate(processed_dir=proc_dir, model_dir=model_dir)
    predictor = PlacementPredictor(model_dir=model_dir)

    from backend.api import agents as agents_router
    from backend.api import ml as ml_router
    from backend.api import rag as rag_router
    from backend.api import search as search_router

    client.app.dependency_overrides[search_router.get_search_engine] = lambda: search_eng
    client.app.dependency_overrides[rag_router.get_rag_service] = lambda: rag
    client.app.dependency_overrides[ml_router.get_ml_predictor] = lambda: predictor
    client.app.dependency_overrides[agents_router.get_agent_llm_service] = lambda: stub_llm
    client.app.dependency_overrides[agents_router.get_agent_predictor] = lambda: predictor

    try:
        # Search students
        s_res = client.post(
            "/api/v1/search/students",
            headers=headers,
            json={"query": "Python SQL", "mode": "hybrid", "branch": "AIML", "min_cgpa": 8.5, "skills": ["Python", "SQL"]},
        )
        assert s_res.status_code == 200
        assert any(item["registration_number"] == "2026AIML777" for item in s_res.json()["items"])

        # Direct ML prediction
        p_res = client.post(
            "/api/v1/ml/predict",
            headers=headers,
            json={
                "CGPA": 8.85,
                "Internships": 1,
                "Projects": 3,
                "Workshops/Certifications": 2,
                "AptitudeTestScore": 85.0,
                "SoftSkillsRating": 4.4,
                "ExtracurricularActivities": "Yes",
                "PlacementTraining": "Yes",
                "SSC_Marks": 88.0,
                "HSC_Marks": 86.0,
            },
        )
        assert p_res.status_code == 200
        assert p_res.json()["predicted_class"] in {"Placed", "NotPlaced"}

        # Upload institutional document
        up = client.post(
            "/api/v1/rag/documents",
            headers=headers,
            files={"file": ("e2e_policy.docx", _make_sample_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        )
        assert up.status_code == 201

        # AI Assistant document, analytics, and student search questions
        for q in (
            "What are the eligibility criteria in the placement policy?",
            "Compare placement percentages across branches.",
            "Find AIML students with CGPA above 8.0 who know Python and SQL.",
        ):
            chat = client.post("/api/v1/agents/chat", headers=headers, json={"query": q})
            assert chat.status_code == 200
            assert chat.json()["status"] == "Completed"

        # Reports export CSV & PDF
        assert client.get("/api/v1/reports/placement-summary?fmt=csv", headers=headers).status_code == 200
        assert client.get("/api/v1/reports/placement-summary?fmt=pdf", headers=headers).status_code == 200
        assert client.get("/api/v1/reports/students-export?fmt=csv", headers=headers).status_code == 200
    finally:
        client.app.dependency_overrides.clear()
