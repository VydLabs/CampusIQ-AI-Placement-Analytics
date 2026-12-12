"""Custom exceptions and FastAPI exception handlers for CampusIQ."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base application error with HTTP status code."""

    def __init__(self, message: str, status_code: int = status.HTTP_400_BAD_REQUEST) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class NotFoundError(AppError):
    def __init__(self, message: str = "Requested resource was not found.") -> None:
        super().__init__(message, status.HTTP_404_NOT_FOUND)


class ConflictError(AppError):
    def __init__(self, message: str = "Resource already exists or violates uniqueness.") -> None:
        super().__init__(message, status.HTTP_409_CONFLICT)


class ValidationAppError(AppError):
    def __init__(self, message: str = "Invalid input data.") -> None:
        super().__init__(message, status.HTTP_422_UNPROCESSABLE_ENTITY)


def register_exception_handlers(app: FastAPI) -> None:
    """Attach standardized JSON error handlers to FastAPI."""

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    @app.exception_handler(IntegrityError)
    async def handle_integrity_error(_request: Request, exc: IntegrityError) -> JSONResponse:
        logger.warning("Database integrity error", extra={"extra_fields": {"error": str(exc.orig)}})
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": "Operation violates a uniqueness or foreign-key constraint."},
        )

    @app.exception_handler(OperationalError)
    async def handle_operational_error(_request: Request, exc: OperationalError) -> JSONResponse:
        logger.error("Database operational error", extra={"extra_fields": {"error": str(exc.orig)}})
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": "Database service is temporarily unavailable."},
        )
