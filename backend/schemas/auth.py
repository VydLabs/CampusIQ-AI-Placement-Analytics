"""Pydantic schemas for authentication, users, and roles."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from database.models import RoleName


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class PublicRegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)


class UserRegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    role_name: RoleName = RoleName.STUDENT
    is_demo: bool = False


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    full_name: str
    role_name: str
    is_active: bool
    is_demo: bool
    student_id: int | None = None
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserRead


class RoleUpdateRequest(BaseModel):
    role_name: RoleName
    is_active: bool | None = None
