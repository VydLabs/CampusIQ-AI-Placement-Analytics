"""Pydantic schemas for branches, students, academics, skills, projects, internships, certifications."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

PlacementStatusLiteral = Literal["Unplaced", "Eligible", "Placed", "Opted Out", "Ineligible"]


class BranchCreate(BaseModel):
    code: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=2, max_length=150)
    degree: str = Field(default="B.Tech", max_length=50)


class BranchRead(BranchCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int


class StudentCreate(BaseModel):
    branch_id: int = Field(gt=0)
    user_id: int | None = Field(default=None, gt=0)
    registration_number: str = Field(min_length=3, max_length=50)
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=30)
    graduation_year: int = Field(ge=2000, le=2100)
    current_semester: int = Field(default=8, ge=1, le=12)
    current_cgpa: float = Field(ge=0.0, le=10.0)
    active_backlogs: int = Field(default=0, ge=0, le=30)
    ssc_percentage: float | None = Field(default=None, ge=0.0, le=100.0)
    hsc_percentage: float | None = Field(default=None, ge=0.0, le=100.0)
    placement_status: PlacementStatusLiteral = "Unplaced"
    is_eligible: bool = True
    is_demo: bool = False
    bio: str | None = None


class StudentUpdate(BaseModel):
    branch_id: int | None = Field(default=None, gt=0)
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=30)
    graduation_year: int | None = Field(default=None, ge=2000, le=2100)
    current_semester: int | None = Field(default=None, ge=1, le=12)
    current_cgpa: float | None = Field(default=None, ge=0.0, le=10.0)
    active_backlogs: int | None = Field(default=None, ge=0, le=30)
    ssc_percentage: float | None = Field(default=None, ge=0.0, le=100.0)
    hsc_percentage: float | None = Field(default=None, ge=0.0, le=100.0)
    placement_status: PlacementStatusLiteral | None = None
    is_eligible: bool | None = None
    bio: str | None = None

class StudentAccountLinkRequest(BaseModel):
    user_id: int = Field(gt=0)


class StudentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None
    branch_id: int
    branch_code: str | None = None
    branch_name: str | None = None
    registration_number: str
    full_name: str
    email: EmailStr
    phone: str | None
    graduation_year: int
    current_semester: int
    current_cgpa: float
    active_backlogs: int
    ssc_percentage: float | None
    hsc_percentage: float | None
    placement_status: str
    is_eligible: bool
    is_demo: bool
    bio: str | None
    created_at: datetime
    updated_at: datetime


class AcademicRecordCreate(BaseModel):
    semester: int = Field(ge=1, le=12)
    sgpa: float = Field(ge=0.0, le=10.0)
    cgpa: float = Field(ge=0.0, le=10.0)
    backlogs: int = Field(default=0, ge=0, le=20)
    credits_earned: int | None = Field(default=None, ge=0, le=60)
    academic_year: str | None = Field(default=None, max_length=20)
    remarks: str | None = Field(default=None, max_length=255)


class AcademicRecordRead(AcademicRecordCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    student_id: int
    created_at: datetime


class SkillCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    category: str | None = Field(default=None, max_length=80)


class SkillRead(SkillCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int


class StudentSkillAssign(BaseModel):
    skill_name: str = Field(min_length=1, max_length=100)
    category: str | None = Field(default=None, max_length=80)
    proficiency_level: Literal["Beginner", "Intermediate", "Advanced", "Expert"] = "Intermediate"
    years_experience: float | None = Field(default=None, ge=0.0, le=20.0)


class StudentSkillRead(BaseModel):
    id: int
    student_id: int
    skill_id: int
    skill_name: str
    category: str | None
    proficiency_level: str
    years_experience: float | None


class ProjectCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    domain: str | None = Field(default=None, max_length=100)
    tech_stack: str | None = Field(default=None, max_length=255)
    description: str | None = None
    project_url: str | None = Field(default=None, max_length=500)
    start_date: date | None = None
    end_date: date | None = None


class ProjectRead(ProjectCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    student_id: int
    created_at: datetime


class InternshipCreate(BaseModel):
    company_name: str = Field(min_length=2, max_length=150)
    role_title: str = Field(min_length=2, max_length=150)
    domain: str | None = Field(default=None, max_length=100)
    duration_months: float | None = Field(default=None, gt=0.0, le=60.0)
    stipend_monthly: float | None = Field(default=None, ge=0.0)
    start_date: date | None = None
    end_date: date | None = None
    description: str | None = None


class InternshipRead(InternshipCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    student_id: int
    created_at: datetime


class CertificationCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    issuing_organization: str = Field(min_length=2, max_length=150)
    credential_id: str | None = Field(default=None, max_length=120)
    issue_date: date | None = None
    expiry_date: date | None = None
    skill_area: str | None = Field(default=None, max_length=100)


class CertificationRead(CertificationCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    student_id: int
    created_at: datetime
