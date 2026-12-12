"""Pydantic schemas for structured, semantic, and hybrid student search."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class StudentSearchRequest(BaseModel):
    query: str | None = None
    mode: Literal["structured", "semantic", "hybrid"] = "hybrid"
    name: str | None = None
    registration_number: str | None = None
    branch: str | None = None
    min_cgpa: float | None = Field(default=None, ge=0.0, le=10.0)
    max_cgpa: float | None = Field(default=None, ge=0.0, le=10.0)
    semester: int | None = Field(default=None, ge=1, le=12)
    graduation_year: int | None = Field(default=None, ge=2000, le=2100)
    skills: list[str] | None = None
    certification_query: str | None = None
    project_query: str | None = None
    has_internship: bool | None = None
    internship_query: str | None = None
    placement_status: str | None = None
    eligible_only: bool | None = None
    company_query: str | None = None
    job_role_query: str | None = None
    sort_by: Literal["relevance", "cgpa_desc", "cgpa_asc", "name_asc"] = "relevance"
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class StudentSearchHit(BaseModel):
    student_id: int
    registration_number: str
    full_name: str
    email: str
    branch_code: str | None
    branch_name: str | None
    graduation_year: int
    current_semester: int
    current_cgpa: float
    active_backlogs: int
    placement_status: str
    is_eligible: bool
    is_demo: bool
    skills: list[str]
    matching_skills: list[str]
    internship_count: int
    project_count: int
    certification_count: int
    relevance_score: float
    semantic_score: float
    relevance_explanation: str


class StudentSearchResponse(BaseModel):
    mode: str
    total: int
    page: int
    page_size: int
    total_pages: int
    index_ready: bool
    items: list[StudentSearchHit]
