"""Finding schema — the atomic unit of a code review result.

Every source of findings (static analysis or AI) must produce findings
that conform to this schema before they enter the pipeline.
"""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class Severity(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    INFO = "INFO"


class Category(str, Enum):
    BUG = "BUG"
    SECURITY = "SECURITY"
    PERFORMANCE = "PERFORMANCE"
    QUALITY = "QUALITY"
    MAINTAINABILITY = "MAINTAINABILITY"


class Source(str, Enum):
    STATIC_ANALYSIS = "STATIC_ANALYSIS"
    AI_ANALYSIS = "AI_ANALYSIS"


class Finding(BaseModel):
    """A single finding from static analysis or AI review."""

    title: str = Field(..., min_length=1, max_length=200)
    severity: Severity
    category: Category
    line: Optional[int] = Field(
        default=None,
        ge=1,
        description="1-based source line number. None if the finding is file-level.",
    )
    source: Source
    description: str = Field(..., min_length=1)
    suggestion: str = Field(..., min_length=1)
    suggested_code: Optional[str] = Field(
        default=None,
        description="Optional replacement code snippet.",
    )

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("title must not be blank")
        return v


class SeverityStatistics(BaseModel):
    """Counts of findings per severity level."""

    total: int = 0
    critical: int = 0
    high: int = 0
    medium: int = 0
    low: int = 0
    info: int = 0

    @classmethod
    def from_findings(cls, findings: list[Finding]) -> "SeverityStatistics":
        counts: dict[str, int] = {s.value.lower(): 0 for s in Severity}
        for f in findings:
            counts[f.severity.value.lower()] += 1
        return cls(
            total=len(findings),
            critical=counts["critical"],
            high=counts["high"],
            medium=counts["medium"],
            low=counts["low"],
            info=counts["info"],
        )
