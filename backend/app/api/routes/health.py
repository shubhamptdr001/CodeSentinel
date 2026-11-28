"""Health check route.

GET /api/health
Returns service liveness and runtime metadata.
"""
from __future__ import annotations

from datetime import datetime, timezone
import sys

from fastapi import APIRouter

router = APIRouter()


@router.get("/health", summary="Health check")
def health() -> dict[str, str]:
    """Return service liveness and basic runtime information."""
    return {
        "status": "ok",
        "service": "CodeSentinel",
        "version": "0.2.0",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "python_version": sys.version.split()[0],
    }
