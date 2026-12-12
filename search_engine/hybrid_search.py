"""Structured, semantic (FAISS), and hybrid student search engine."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.config import settings
from database.models import (
    Application,
    Branch,
    Certification,
    Company,
    Internship,
    PlacementDrive,
    PlacementOffer,
    Project,
    Skill,
    Student,
    StudentSkill,
)
from search_engine.document_builder import build_student_document, load_enriched_students
from search_engine.embedder import TextEmbedder, get_default_embedder


class StudentSearchEngine:
    """Combines SQL exact filtering with local FAISS semantic retrieval."""

    def __init__(
        self,
        index_dir: Path | None = None,
        embedder: TextEmbedder | None = None,
    ) -> None:
        self.index_dir = index_dir or settings.FAISS_INDEX_DIR
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.index_dir / "students.index"
        self.meta_path = self.index_dir / "students_meta.json"
        self.embedder = embedder or get_default_embedder()

    def index_exists(self) -> bool:
        return self.index_path.exists() and self.meta_path.exists()

    def rebuild_index(self, db: Session) -> dict[str, Any]:
        """Generate local embeddings for all student profiles and persist FAISS index."""
        students = load_enriched_students(db)
        if not students:
            # Remove stale index if DB has 0 students
            if self.index_path.exists():
                self.index_path.unlink()
            self.meta_path.write_text("[]", encoding="utf-8")
            return {"indexed_students": 0, "index_path": str(self.index_path)}

        docs: list[str] = []
        metadata: list[dict[str, Any]] = []
        for st in students:
            text, meta = build_student_document(st)
            docs.append(text)
            metadata.append(meta)

        vectors = self.embedder.encode(docs)
        dim = vectors.shape[1]
        import faiss

        index = faiss.IndexFlatIP(dim)
        index.add(vectors)
        faiss.write_index(index, str(self.index_path))
        self.meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

        return {
            "indexed_students": len(students),
            "embedding_dim": int(dim),
            "index_path": str(self.index_path),
        }

    def _semantic_scores(self, query_text: str, candidate_ids: set[int] | None = None) -> dict[int, float]:
        if not query_text.strip() or not self.index_exists():
            return {}
        metadata = json.loads(self.meta_path.read_text(encoding="utf-8"))
        if not metadata:
            return {}

        import faiss

        index = faiss.read_index(str(self.index_path))
        q_vec = self.embedder.encode([query_text.strip()])
        k = min(len(metadata), index.ntotal)
        if k == 0:
            return {}
        scores, indices = index.search(q_vec, k)

        result: dict[int, float] = {}
        for score, idx in zip(scores[0], indices[0]):
            if idx < 0 or idx >= len(metadata):
                continue
            sid = int(metadata[idx]["student_id"])
            if candidate_ids is not None and sid not in candidate_ids:
                continue
            result[sid] = float(score)
        return result

    def _sql_filter_ids(
        self,
        db: Session,
        *,
        name: str | None = None,
        registration_number: str | None = None,
        branch: str | None = None,
        min_cgpa: float | None = None,
        max_cgpa: float | None = None,
        semester: int | None = None,
        graduation_year: int | None = None,
        skills: list[str] | None = None,
        certification_query: str | None = None,
        project_query: str | None = None,
        has_internship: bool | None = None,
        internship_query: str | None = None,
        placement_status: str | None = None,
        eligible_only: bool | None = None,
        company_query: str | None = None,
        job_role_query: str | None = None,
        restrict_student_id: int | None = None,
    ) -> list[int]:
        q = db.query(Student.id).join(Branch, Student.branch_id == Branch.id)

        if restrict_student_id is not None:
            q = q.filter(Student.id == restrict_student_id)
        if name:
            q = q.filter(Student.full_name.ilike(f"%{name.strip()}%"))
        if registration_number:
            q = q.filter(Student.registration_number.ilike(f"%{registration_number.strip()}%"))
        if branch:
            b = branch.strip()
            q = q.filter((func.upper(Branch.code) == b.upper()) | (Branch.name.ilike(f"%{b}%")))
        if min_cgpa is not None:
            q = q.filter(Student.current_cgpa >= min_cgpa)
        if max_cgpa is not None:
            q = q.filter(Student.current_cgpa <= max_cgpa)
        if semester is not None:
            q = q.filter(Student.current_semester == semester)
        if graduation_year is not None:
            q = q.filter(Student.graduation_year == graduation_year)
        if placement_status:
            q = q.filter(func.lower(Student.placement_status) == placement_status.strip().lower())
        if eligible_only is True:
            q = q.filter(Student.is_eligible.is_(True), Student.placement_status != "Opted Out")

        if skills:
            for sk in skills:
                sk_clean = sk.strip().lower()
                if not sk_clean:
                    continue
                subq = (
                    db.query(StudentSkill.student_id)
                    .join(Skill, StudentSkill.skill_id == Skill.id)
                    .filter(func.lower(Skill.name) == sk_clean)
                )
                q = q.filter(Student.id.in_(subq))

        if certification_query:
            pat = f"%{certification_query.strip()}%"
            subq = db.query(Certification.student_id).filter(
                (Certification.title.ilike(pat)) | (Certification.skill_area.ilike(pat))
            )
            q = q.filter(Student.id.in_(subq))

        if project_query:
            pat = f"%{project_query.strip()}%"
            subq = db.query(Project.student_id).filter(
                (Project.title.ilike(pat))
                | (Project.domain.ilike(pat))
                | (Project.tech_stack.ilike(pat))
                | (Project.description.ilike(pat))
            )
            q = q.filter(Student.id.in_(subq))

        if has_internship is True:
            subq = db.query(Internship.student_id)
            q = q.filter(Student.id.in_(subq))
        elif has_internship is False:
            subq = db.query(Internship.student_id)
            q = q.filter(~Student.id.in_(subq))

        if internship_query:
            pat = f"%{internship_query.strip()}%"
            subq = db.query(Internship.student_id).filter(
                (Internship.company_name.ilike(pat))
                | (Internship.role_title.ilike(pat))
                | (Internship.domain.ilike(pat))
                | (Internship.description.ilike(pat))
            )
            q = q.filter(Student.id.in_(subq))

        if company_query:
            pat = f"%{company_query.strip()}%"
            subq = (
                db.query(Application.student_id)
                .join(PlacementDrive, Application.drive_id == PlacementDrive.id)
                .join(Company, PlacementDrive.company_id == Company.id)
                .filter(Company.name.ilike(pat))
            )
            q = q.filter(Student.id.in_(subq))

        if job_role_query:
            pat = f"%{job_role_query.strip()}%"
            subq = (
                db.query(Application.student_id)
                .join(PlacementDrive, Application.drive_id == PlacementDrive.id)
                .outerjoin(PlacementOffer, PlacementOffer.application_id == Application.id)
                .filter((PlacementDrive.job_role.ilike(pat)) | (PlacementOffer.offered_role.ilike(pat)))
            )
            q = q.filter(Student.id.in_(subq))

        return [row[0] for row in q.distinct().all()]

    def search(
        self,
        db: Session,
        *,
        query: str | None = None,
        mode: str = "hybrid",
        name: str | None = None,
        registration_number: str | None = None,
        branch: str | None = None,
        min_cgpa: float | None = None,
        max_cgpa: float | None = None,
        semester: int | None = None,
        graduation_year: int | None = None,
        skills: list[str] | None = None,
        certification_query: str | None = None,
        project_query: str | None = None,
        has_internship: bool | None = None,
        internship_query: str | None = None,
        placement_status: str | None = None,
        eligible_only: bool | None = None,
        company_query: str | None = None,
        job_role_query: str | None = None,
        sort_by: str = "relevance",
        page: int = 1,
        page_size: int = 20,
        restrict_student_id: int | None = None,
    ) -> dict[str, Any]:
        """Execute structured, semantic, or hybrid search with strict hard filtering."""
        filtered_ids = self._sql_filter_ids(
            db,
            name=name,
            registration_number=registration_number,
            branch=branch,
            min_cgpa=min_cgpa,
            max_cgpa=max_cgpa,
            semester=semester,
            graduation_year=graduation_year,
            skills=skills,
            certification_query=certification_query,
            project_query=project_query,
            has_internship=has_internship,
            internship_query=internship_query,
            placement_status=placement_status,
            eligible_only=eligible_only,
            company_query=company_query,
            job_role_query=job_role_query,
            restrict_student_id=restrict_student_id,
        )

        if not filtered_ids:
            return {
                "mode": mode,
                "total": 0,
                "page": page,
                "page_size": page_size,
                "total_pages": 0,
                "items": [],
                "index_ready": self.index_exists(),
            }

        students = load_enriched_students(db, filtered_ids)

        # Ensure FAISS index exists automatically when semantic/hybrid query is issued
        if mode in {"semantic", "hybrid"} and query and query.strip() and not self.index_exists():
            self.rebuild_index(db)

        sem_scores: dict[int, float] = {}
        if mode in {"semantic", "hybrid"} and query and query.strip():
            sem_scores = self._semantic_scores(query.strip(), set(filtered_ids))

        req_skills = {s.strip().lower() for s in (skills or []) if s.strip()}
        q_tokens = [t.lower() for t in (query or "").split() if len(t) >= 2]

        scored_results: list[dict[str, Any]] = []
        for st in students:
            st_skills = [link.skill.name for link in st.student_skills if link.skill]
            st_skills_lower = {s.lower() for s in st_skills}
            matched_skills = [s for s in st_skills if s.lower() in req_skills or any(t in s.lower() for t in q_tokens)]

            # Structured text/filter match boost
            text_blob = " ".join(
                [
                    st.full_name,
                    st.registration_number,
                    st.branch.code if st.branch else "",
                    st.branch.name if st.branch else "",
                    " ".join(st_skills),
                    " ".join(i.domain or "" for i in st.internships),
                    " ".join(p.title + " " + (p.tech_stack or "") for p in st.projects),
                ]
            ).lower()
            lexical_hits = sum(1 for t in q_tokens if t in text_blob)
            lexical_score = (lexical_hits / len(q_tokens)) if q_tokens else 0.0
            sem_score = max(0.0, sem_scores.get(st.id, 0.0))

            if mode == "structured":
                combined_score = round(0.5 * lexical_score + 0.5 * (st.current_cgpa / 10.0), 4)
            elif mode == "semantic":
                combined_score = round(sem_score, 4)
            else:
                combined_score = round(0.65 * sem_score + 0.25 * lexical_score + 0.10 * (st.current_cgpa / 10.0), 4)

            reasons: list[str] = []
            if branch and st.branch:
                reasons.append(f"Branch {st.branch.code}")
            if min_cgpa is not None:
                reasons.append(f"CGPA {st.current_cgpa:.2f} >= {min_cgpa}")
            if matched_skills:
                reasons.append(f"Matched skills: {', '.join(matched_skills)}")
            if st.internships:
                reasons.append(f"{len(st.internships)} internship(s)")
            if sem_score > 0:
                reasons.append(f"Semantic similarity: {sem_score:.2f}")
            if not reasons:
                reasons.append(f"CGPA {st.current_cgpa:.2f} | {st.placement_status}")

            scored_results.append(
                {
                    "student_id": st.id,
                    "registration_number": st.registration_number,
                    "full_name": st.full_name,
                    "email": st.email,
                    "branch_code": st.branch.code if st.branch else None,
                    "branch_name": st.branch.name if st.branch else None,
                    "graduation_year": st.graduation_year,
                    "current_semester": st.current_semester,
                    "current_cgpa": st.current_cgpa,
                    "active_backlogs": st.active_backlogs,
                    "placement_status": st.placement_status,
                    "is_eligible": st.is_eligible,
                    "is_demo": st.is_demo,
                    "skills": st_skills,
                    "matching_skills": matched_skills,
                    "internship_count": len(st.internships),
                    "project_count": len(st.projects),
                    "certification_count": len(st.certifications),
                    "relevance_score": combined_score,
                    "semantic_score": round(sem_score, 4),
                    "relevance_explanation": "; ".join(reasons),
                }
            )

        if sort_by == "cgpa_desc":
            scored_results.sort(key=lambda x: x["current_cgpa"], reverse=True)
        elif sort_by == "cgpa_asc":
            scored_results.sort(key=lambda x: x["current_cgpa"])
        elif sort_by == "name_asc":
            scored_results.sort(key=lambda x: x["full_name"].lower())
        else:
            scored_results.sort(key=lambda x: (x["relevance_score"], x["current_cgpa"]), reverse=True)

        total = len(scored_results)
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        start = (page - 1) * page_size
        paged = scored_results[start : start + page_size]

        return {
            "mode": mode,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "items": paged,
            "index_ready": self.index_exists(),
        }
