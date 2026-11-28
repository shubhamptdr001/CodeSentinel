"""Health check route.

GET /api/v1/health
Returns service status and version information.
No authentication required.
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone

from fastapi import APIRouter

router = APIRouter()


@router.get("/health", summary="Health check")
def health() -> dict:
    """Return service liveness and basic runtime information."""
    return {
        "status": "ok",
        "service": "CodeSentinel",
        "version": "0.1.0",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "python_version": sys.version.split()[0],
    }
