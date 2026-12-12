"""Validated, RBAC-aware read-only tool wrappers for LangGraph specialist agents."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from backend.services.analytics_service import compute_placement_analytics
from backend.services.student_service import (
    get_student_or_404,
    list_academic_records,
    list_certifications,
    list_internships,
    list_projects,
    list_student_skills,
    to_student_read,
)
from database.models import RoleName
from llm.rag_service import InstitutionalRAGService
from ml.predict import PlacementPredictor
from reports.exporters import analytics_to_csv_bytes, students_to_csv_bytes
from search_engine.hybrid_search import StudentSearchEngine


class AgentToolBox:
    """Exposes validated, non-SQL-arbitrary tools backed by real CampusIQ services."""

    def __init__(
        self,
        *,
        db: Session,
        user_role: str,
        user_student_id: int | None,
        search_engine: StudentSearchEngine,
        rag_service: InstitutionalRAGService,
        predictor: PlacementPredictor,
    ) -> None:
        self.db = db
        self.user_role = user_role
        self.user_student_id = user_student_id
        self.search_engine = search_engine
        self.rag_service = rag_service
        self.predictor = predictor

    def _check_staff_role(self, tool_name: str) -> None:
        if self.user_role == RoleName.STUDENT.value:
            raise PermissionError(
                f"Role '{self.user_role}' is not authorized to execute '{tool_name}' across institutional records."
            )

    def search_students(
        self,
        *,
        query: str | None = None,
        branch: str | None = None,
        min_cgpa: float | None = None,
        max_cgpa: float | None = None,
        graduation_year: int | None = None,
        skills: list[str] | None = None,
        has_internship: bool | None = None,
        internship_query: str | None = None,
        placement_status: str | None = None,
        eligible_only: bool | None = None,
        page_size: int = 20,
    ) -> dict[str, Any]:
        restrict_id = self.user_student_id if self.user_role == RoleName.STUDENT.value else None
        return self.search_engine.search(
            self.db,
            query=query,
            mode="hybrid",
            branch=branch,
            min_cgpa=min_cgpa,
            max_cgpa=max_cgpa,
            graduation_year=graduation_year,
            skills=skills,
            has_internship=has_internship,
            internship_query=internship_query,
            placement_status=placement_status,
            eligible_only=eligible_only,
            page=1,
            page_size=page_size,
            restrict_student_id=restrict_id,
        )

    def get_student_profile(self, student_id: int) -> dict[str, Any]:
        if self.user_role == RoleName.STUDENT.value and self.user_student_id != student_id:
            raise PermissionError("Students may only inspect their own profile.")
        st = get_student_or_404(self.db, student_id)
        return {
            "profile": to_student_read(st).model_dump(),
            "skills": [s.model_dump() for s in list_student_skills(self.db, student_id)],
            "academics": [
                {"semester": a.semester, "sgpa": a.sgpa, "cgpa": a.cgpa, "backlogs": a.backlogs}
                for a in list_academic_records(self.db, student_id)
            ],
            "projects": [{"title": p.title, "domain": p.domain, "tech_stack": p.tech_stack} for p in list_projects(self.db, student_id)],
            "internships": [
                {"company": i.company_name, "role": i.role_title, "domain": i.domain, "months": i.duration_months}
                for i in list_internships(self.db, student_id)
            ],
            "certifications": [
                {"title": c.title, "issuer": c.issuing_organization} for c in list_certifications(self.db, student_id)
            ],
        }

    def get_placement_statistics(
        self,
        *,
        branch_id: int | None = None,
        graduation_year: int | None = None,
        company_id: int | None = None,
    ) -> dict[str, Any]:
        self._check_staff_role("get_placement_statistics")
        return compute_placement_analytics(
            self.db,
            branch_id=branch_id,
            graduation_year=graduation_year,
            company_id=company_id,
        )

    def get_branch_placement_report(self, graduation_year: int | None = None) -> dict[str, Any]:
        self._check_staff_role("get_branch_placement_report")
        analytics = compute_placement_analytics(self.db, graduation_year=graduation_year)
        return {
            "has_sufficient_data": analytics["has_sufficient_data"],
            "definitions": analytics["definitions"],
            "kpis": analytics["kpis"],
            "branch_wise": analytics["branch_wise"],
        }

    def get_company_placement_report(self) -> dict[str, Any]:
        self._check_staff_role("get_company_placement_report")
        analytics = compute_placement_analytics(self.db)
        return {
            "has_sufficient_data": analytics["has_sufficient_data"],
            "company_wise": analytics["company_wise"],
            "drive_outcomes": analytics["drive_outcomes"],
        }

    def predict_placement(self, features: dict[str, Any]) -> dict[str, Any]:
        if not self.predictor.is_ready():
            raise FileNotFoundError("Placement ML model is not trained yet. Run ml/train.py first.")
        return self.predictor.predict(features)

    def search_placement_documents(self, query: str, top_k: int = 5) -> list[dict[str, Any]]:
        return self.rag_service.retrieve(query, top_k=top_k)

    def generate_placement_report(
        self,
        *,
        analytics: dict[str, Any] | None = None,
        students: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        summary: dict[str, Any] = {"report_type": "analytical_summary"}
        if students is not None:
            skill_counts: dict[str, int] = {}
            for s in students:
                for sk in s.get("skills", []):
                    skill_counts[sk] = skill_counts.get(sk, 0) + 1
            summary["student_count"] = len(students)
            summary["top_skills"] = sorted(skill_counts.items(), key=lambda kv: kv[1], reverse=True)
            summary["csv_bytes_len"] = len(students_to_csv_bytes(students))
        if analytics is not None:
            summary["kpis"] = analytics.get("kpis", {})
            summary["csv_bytes_len"] = len(analytics_to_csv_bytes(analytics))
        return summary
