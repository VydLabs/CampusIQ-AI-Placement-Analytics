"""Common pagination and health schemas."""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)


class ComponentStatus(BaseModel):
    name: str
    healthy: bool
    status: str
    detail: str | None = None


class HealthResponse(BaseModel):
    status: str
    app_name: str
    environment: str
    components: list[ComponentStatus]
