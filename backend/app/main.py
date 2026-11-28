"""FastAPI application factory.

Business logic must NOT live in this file.
This module only assembles the application:
- creates the FastAPI instance
- registers middleware (CORS)
- mounts API routers
- defines startup/shutdown lifecycle hooks
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import health as health_router
from app.core.config import settings


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="CodeSentinel",
        description="Multi-Language Autonomous Code Review Agent",
        version="0.1.0",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
    )

    # CORS — only allow the configured frontend origin.
    # In production, replace with the deployed frontend URL.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Accept"],
    )

    # Mount routers
    api_v1_prefix = "/api/v1"
    app.include_router(health_router.router, prefix=api_v1_prefix, tags=["health"])

    return app


# Module-level app instance used by uvicorn
app = create_app()
