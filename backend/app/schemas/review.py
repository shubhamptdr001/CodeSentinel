"""Review request and response schemas."""
from __future__ import annotations

from enum import Enum
from typing import Optional
from datetime import datetime
import uuid

from pydantic import BaseModel, Field

from app.schemas.finding import Finding, SeverityStatistics


class SupportedLanguage(str, Enum):
    PYTHON = "python"
    CPP = "cpp"
    JAVA = "java"
    JAVASCRIPT = "javascript"


class DetectionStatus(str, Enum):
    EXPLICIT = "explicit"       # user selected the language
    DETECTED = "detected"       # auto-detected with sufficient confidence
    AMBIGUOUS = "ambiguous"     # could not determine with sufficient confidence


class ReviewStatus(str, Enum):
    COMPLETE = "complete"       # all analyzers ran without fatal error
    PARTIAL = "partial"         # at least one analyzer failed but some results returned
    FAILED = "failed"           # no results could be produced


class AnalyzerAvailability(str, Enum):
    OK = "ok"
    UNAVAILABLE = "unavailable"  # tool not installed
    TIMEOUT = "timeout"
    ERROR = "error"
    SKIPPED = "skipped"


class AnalyzerStatus(BaseModel):
    static: AnalyzerAvailability = AnalyzerAvailability.SKIPPED
    ai: AnalyzerAvailability = AnalyzerAvailability.SKIPPED


# ---------------------------------------------------------------------------
# Request
# ---------------------------------------------------------------------------

class ReviewRequest(BaseModel):
    """Request body for POST /api/v1/review."""

    source_code: str = Field(
        ...,
        min_length=1,
        description="Source code to review.",
    )
    language: Optional[SupportedLanguage] = Field(
        default=None,
        description="Explicit language selection. If omitted, auto-detection is attempted.",
    )
    filename: Optional[str] = Field(
        default=None,
        max_length=255,
        description="Original filename, used as a hint for language detection.",
    )


# ---------------------------------------------------------------------------
# Response
# ---------------------------------------------------------------------------

class ReviewResponse(BaseModel):
    """Response body for POST /api/v1/review."""

    review_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    language: Optional[str] = None
    detection_status: DetectionStatus
    detection_confidence: float = Field(ge=0.0, le=1.0)
    status: ReviewStatus
    summary: str
    statistics: SeverityStatistics
    findings: list[Finding]
    analyzer_status: AnalyzerStatus
    created_at: datetime = Field(default_factory=datetime.utcnow)


class ReviewSummary(BaseModel):
    """Lightweight entry for the review list endpoint."""

    review_id: str
    language: Optional[str]
    status: ReviewStatus
    total_findings: int
    created_at: datetime
