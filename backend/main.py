"""FastAPI application entrypoint for CampusIQ."""

from __future__ import annotations

try:
    import faiss  # noqa: F401  # Preload on main thread before any worker/anyio threads start on Windows
except Exception:
    pass

import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from backend.api import agents, analytics, auth, health, ml, placements, rag, reports, search, students
from backend.config import settings
from backend.exceptions import register_exception_handlers
from backend.logging_config import configure_logging

configure_logging(settings.LOG_LEVEL)
logger = logging.getLogger("campusiq.api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.ensure_runtime_dirs()
    logger.info("CampusIQ backend starting", extra={"extra_fields": {"env": settings.APP_ENV}})
    yield
    logger.info("CampusIQ backend shutting down")


def create_app() -> FastAPI:
    app = FastAPI(
        title="CampusIQ – AI Placement Analytics API",
        version="1.0.0",
        description="Modular REST API for campus placement management, analytics, ML prediction, hybrid search, RAG, and LangGraph agents.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_logging_middleware(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        logger.info(
            "HTTP request",
            extra={
                "extra_fields": {
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": elapsed_ms,
                }
            },
        )
        return response

    register_exception_handlers(app)

    for router in (
        health.router,
        auth.router,
        students.router,
        placements.router,
        ml.router,
        analytics.router,
        search.router,
        rag.router,
        reports.router,
        agents.router,
    ):
        app.include_router(router)

    return app


app = create_app()
