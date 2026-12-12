"""Pydantic schemas for companies, drives, applications, interview rounds, and offers."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from database.models import ApplicationStatus, JoiningStatus

DriveStatusLiteral = Literal["Planned", "Open", "In Progress", "Closed", "Completed"]
RoundStatusLiteral = Literal["Scheduled", "Passed", "Failed", "Pending", "Absent"]


class CompanyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    industry: str | None = Field(default=None, max_length=100)
    website: str | None = Field(default=None, max_length=255)
    location: str | None = Field(default=None, max_length=150)
    tier: str | None = Field(default=None, max_length=40)
    description: str | None = None
    is_demo: bool = False


class CompanyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    industry: str | None = Field(default=None, max_length=100)
    website: str | None = Field(default=None, max_length=255)
    location: str | None = Field(default=None, max_length=150)
    tier: str | None = Field(default=None, max_length=40)
    description: str | None = None


class CompanyRead(CompanyCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime
    updated_at: datetime


class PlacementDriveCreate(BaseModel):
    company_id: int = Field(gt=0)
    drive_title: str = Field(min_length=2, max_length=200)
    job_role: str = Field(min_length=2, max_length=150)
    academic_year: str = Field(min_length=4, max_length=20)
    drive_date: date | None = None
    application_deadline: date | None = None
    min_cgpa: float = Field(default=0.0, ge=0.0, le=10.0)
    max_backlogs: int = Field(default=0, ge=0, le=20)
    eligible_branches: str | None = Field(default=None, max_length=255)
    target_graduation_year: int | None = Field(default=None, ge=2000, le=2100)
    package_lpa_min: float | None = Field(default=None, ge=0.0)
    package_lpa_max: float | None = Field(default=None, ge=0.0)
    job_location: str | None = Field(default=None, max_length=150)
    status: DriveStatusLiteral = "Open"
    description: str | None = None
    is_demo: bool = False


class PlacementDriveUpdate(BaseModel):
    drive_title: str | None = Field(default=None, min_length=2, max_length=200)
    job_role: str | None = Field(default=None, min_length=2, max_length=150)
    academic_year: str | None = Field(default=None, min_length=4, max_length=20)
    drive_date: date | None = None
    application_deadline: date | None = None
    min_cgpa: float | None = Field(default=None, ge=0.0, le=10.0)
    max_backlogs: int | None = Field(default=None, ge=0, le=20)
    eligible_branches: str | None = Field(default=None, max_length=255)
    target_graduation_year: int | None = Field(default=None, ge=2000, le=2100)
    package_lpa_min: float | None = Field(default=None, ge=0.0)
    package_lpa_max: float | None = Field(default=None, ge=0.0)
    job_location: str | None = Field(default=None, max_length=150)
    status: DriveStatusLiteral | None = None
    description: str | None = None


class PlacementDriveRead(PlacementDriveCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    company_name: str | None = None
    created_at: datetime
    updated_at: datetime


class ApplicationCreate(BaseModel):
    student_id: int = Field(gt=0)
    drive_id: int = Field(gt=0)
    status: ApplicationStatus = ApplicationStatus.APPLIED
    remarks: str | None = None
    is_demo: bool = False


class ApplicationStatusUpdate(BaseModel):
    status: ApplicationStatus
    remarks: str | None = None


class ApplicationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    student_id: int
    drive_id: int
    student_name: str | None = None
    registration_number: str | None = None
    drive_title: str | None = None
    company_name: str | None = None
    job_role: str | None = None
    status: str
    applied_at: datetime
    updated_at: datetime
    remarks: str | None
    is_demo: bool


class InterviewRoundCreate(BaseModel):
    round_number: int = Field(ge=1, le=20)
    round_name: str = Field(min_length=2, max_length=120)
    round_type: str | None = Field(default=None, max_length=60)
    scheduled_at: datetime | None = None
    interviewer_name: str | None = Field(default=None, max_length=150)
    status: RoundStatusLiteral = "Scheduled"
    score: float | None = Field(default=None, ge=0.0, le=100.0)
    feedback: str | None = None


class InterviewRoundUpdate(BaseModel):
    round_name: str | None = Field(default=None, min_length=2, max_length=120)
    round_type: str | None = Field(default=None, max_length=60)
    scheduled_at: datetime | None = None
    interviewer_name: str | None = Field(default=None, max_length=150)
    status: RoundStatusLiteral | None = None
    score: float | None = Field(default=None, ge=0.0, le=100.0)
    feedback: str | None = None


class InterviewRoundRead(InterviewRoundCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    application_id: int
    created_at: datetime
    updated_at: datetime


class OfferCreate(BaseModel):
    application_id: int = Field(gt=0)
    offered_role: str = Field(min_length=2, max_length=150)
    ctc_lpa: float = Field(gt=0.0, le=500.0)
    base_salary_lpa: float | None = Field(default=None, gt=0.0, le=500.0)
    joining_location: str | None = Field(default=None, max_length=150)
    offer_date: date | None = None
    acceptance_deadline: date | None = None
    offer_status: Literal[
        "Offer received",
        "Offer accepted",
        "Offer rejected",
        "Joined",
    ] = "Offer received"
    joining_status: JoiningStatus = JoiningStatus.PENDING
    joining_date: date | None = None
    remarks: str | None = None
    is_demo: bool = False


class OfferUpdate(BaseModel):
    offer_status: Literal[
        "Offer received",
        "Offer accepted",
        "Offer rejected",
        "Joined",
    ] | None = None
    joining_status: JoiningStatus | None = None
    joining_date: date | None = None
    remarks: str | None = None


class OfferRead(OfferCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    student_id: int | None = None
    student_name: str | None = None
    company_name: str | None = None
    created_at: datetime
    updated_at: datetime
