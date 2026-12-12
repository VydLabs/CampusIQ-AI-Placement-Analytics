"""Tests for LangGraph specialist agents, multi-step routing, RBAC, memory isolation, and reports."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from llm.client import HuggingFaceLLMService, LLMResponse
from llm.rag_service import InstitutionalRAGService
from ml.ingest import clean_dataframe
from ml.predict import PlacementPredictor
from ml.train import train_and_evaluate
from search_engine.hybrid_search import StudentSearchEngine
from tests.test_llm_and_rag import _make_sample_docx_bytes
from tests.test_ml_pipeline import _make_synthetic_ml_split
from tests.test_search_engine import DeterministicTestEmbedder, _seed_search_students


class RoutingStubLLMService(HuggingFaceLLMService):
    """Test double that handles both supervisor JSON routing and grounded synthesis."""

    def __init__(self) -> None:
        super().__init__(token="test-token", model_id="Qwen/Qwen3-4B-Instruct-2507")

    def chat_completion(self, messages, *, temperature=None, max_tokens=None) -> LLMResponse:
        sys_msg = messages[0]["content"]
        user_msg = messages[-1]["content"]

        if "Supervisor Agent" in sys_msg:
            ql = user_msg.lower()
            if "predict" in ql or "likelihood" in ql:
                plan = ["ml_prediction"]
                params = {
                    "ml_features": {
                        "CGPA": 8.9,
                        "Internships": 2,
                        "Projects": 3,
                        "Workshops/Certifications": 2,
                        "AptitudeTestScore": 85.0,
                        "SoftSkillsRating": 4.5,
                        "ExtracurricularActivities": "Yes",
                        "PlacementTraining": "Yes",
                        "SSC_Marks": 88.0,
                        "HSC_Marks": 86.0,
                    }
                }
            elif "policy" in ql or "eligibility criteria" in ql:
                plan = ["knowledge_retrieval"]
                params = {}
            elif "summarize" in ql and "aiml" in ql:
                plan = ["placement_analytics", "student_search", "report_generation"]
                params = {"branch": "AIML", "placement_status": "Unplaced", "eligible_only": True}
            elif "find" in ql or "students" in ql:
                plan = ["student_search"]
                params = {"branch": "AIML", "min_cgpa": 8.0, "skills": ["Python", "SQL"]}
            else:
                plan = ["placement_analytics"]
                params = {}
            payload = json.dumps({"plan": plan, "routing_reason": f"Test route {plan}", "params": params})
            return LLMResponse(content=payload, model_id=self.model_id, provider="stub")

        return LLMResponse(
            content=f"Grounded summary generated from verified tools for: {user_msg[:120]}",
            model_id=self.model_id,
            provider="stub",
        )


def test_all_five_langgraph_workflows_and_memory_isolation(
    client: TestClient, db_session: Session, role_users: dict, tmp_path: Path
) -> None:
    _seed_search_students(db_session)

    embedder = DeterministicTestEmbedder()
    search_eng = StudentSearchEngine(index_dir=tmp_path / "search_idx", embedder=embedder)
    search_eng.rebuild_index(db_session)

    stub_llm = RoutingStubLLMService()
    rag = InstitutionalRAGService(
        upload_dir=tmp_path / "uploads",
        index_dir=tmp_path / "rag_idx",
        embedder=embedder,
        llm_service=stub_llm,
    )
    rag.ingest_bytes(
        db_session,
        filename="policy.docx",
        content=_make_sample_docx_bytes(),
        category="Policy",
    )

    proc_dir = tmp_path / "proc"
    model_dir = tmp_path / "models"
    proc_dir.mkdir()
    for sp, n, seed in [("train", 120, 1), ("validation", 40, 2), ("test", 40, 3)]:
        clean_dataframe(_make_synthetic_ml_split(n, seed)).to_csv(proc_dir / f"{sp}.csv", index=False)
    train_and_evaluate(processed_dir=proc_dir, model_dir=model_dir)
    predictor = PlacementPredictor(model_dir=model_dir)

    from backend.api import agents as agents_router
    from backend.api import rag as rag_router
    from backend.api import search as search_router

    client.app.dependency_overrides[search_router.get_search_engine] = lambda: search_eng
    client.app.dependency_overrides[rag_router.get_rag_service] = lambda: rag
    client.app.dependency_overrides[agents_router.get_agent_llm_service] = lambda: stub_llm
    client.app.dependency_overrides[agents_router.get_agent_predictor] = lambda: predictor

    try:
        officer_h = role_users["officer"]["headers"]
        student_h = role_users["student1"]["headers"]

        # 1. Student discovery
        r1 = client.post(
            "/api/v1/agents/chat",
            headers=officer_h,
            json={"query": "Find AIML students with CGPA above 8.0 who know Python and SQL."},
        )
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["status"] == "Completed"
        assert d1["tool_calls"][0]["tool"] == "search_students"
        assert d1["tool_results"]["student_search"]["total"] == 1
        thread_id = d1["thread_id"]

        # 2. Placement analytics
        r2 = client.post(
            "/api/v1/agents/chat",
            headers=officer_h,
            json={"query": "Compare placement percentages across branches.", "thread_id": thread_id},
        )
        assert r2.status_code == 200
        assert r2.json()["tool_calls"][0]["tool"] == "get_branch_placement_report"

        # 3. ML prediction
        r3 = client.post(
            "/api/v1/agents/chat",
            headers=officer_h,
            json={"query": "Estimate the placement likelihood for this student."},
        )
        assert r3.status_code == 200
        assert r3.json()["tool_calls"][0]["tool"] == "predict_placement"
        assert "predicted_class" in r3.json()["tool_results"]["ml_prediction"]

        # 4. Institutional knowledge RAG
        r4 = client.post(
            "/api/v1/agents/chat",
            headers=officer_h,
            json={"query": "What are the eligibility criteria for the current placement policy?"},
        )
        assert r4.status_code == 200
        assert r4.json()["tool_calls"][0]["tool"] == "search_placement_documents"
        assert r4.json()["sources"][0]["name"] == "policy.docx"

        # 5. Multi-step request
        r5 = client.post(
            "/api/v1/agents/chat",
            headers=officer_h,
            json={"query": "Find eligible unplaced AIML students and summarize their skills."},
        )
        assert r5.status_code == 200
        d5 = r5.json()
        assert [tc["tool"] for tc in d5["tool_calls"]] == [
            "get_placement_statistics",
            "search_students",
            "generate_placement_report",
        ]

        # Conversation isolation: student1 cannot read or hijack officer's thread_id
        leak = client.get(f"/api/v1/agents/conversations/{thread_id}", headers=student_h)
        assert leak.status_code == 403
        hijack = client.post(
            "/api/v1/agents/chat",
            headers=student_h,
            json={"query": "Hi", "thread_id": thread_id},
        )
        assert hijack.status_code == 403

        # Execution history endpoint returns real traces
        execs = client.get("/api/v1/agents/executions", headers=officer_h)
        assert execs.status_code == 200
        assert len(execs.json()) >= 5

        # Reports CSV & PDF endpoints
        csv_rep = client.get("/api/v1/reports/placement-summary?fmt=csv", headers=officer_h)
        assert csv_rep.status_code == 200
        assert "text/csv" in csv_rep.headers["content-type"]

        pdf_rep = client.get("/api/v1/reports/placement-summary?fmt=pdf", headers=officer_h)
        assert pdf_rep.status_code == 200
        assert pdf_rep.content[:4] == b"%PDF"
    finally:
        client.app.dependency_overrides.clear()
