"""Finding and evidence schemas for repository-scale code review."""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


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
    ARCHITECTURE = "ARCHITECTURE"
    MAINTAINABILITY = "MAINTAINABILITY"
    QUALITY = "QUALITY"


class FindingSource(str, Enum):
    STATIC_ANALYSIS = "STATIC_ANALYSIS"
    AI_INVESTIGATION = "AI_INVESTIGATION"
    HYBRID = "HYBRID"


class VerificationStatus(str, Enum):
    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    REJECTED = "rejected"


class Evidence(BaseModel):
    """Concrete source or static-tool evidence backing a finding."""

    evidence_id: str = Field(..., min_length=1)
    file_path: str = Field(..., min_length=1)
    start_line: int = Field(..., ge=1)
    end_line: int = Field(..., ge=1)
    excerpt: str = Field(..., min_length=1)
    source: FindingSource


class Finding(BaseModel):
    """Validated code-review finding."""

    finding_id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1, max_length=200)
    severity: Severity
    category: Category
    confidence: float = Field(..., ge=0.0, le=1.0)
    file_path: str = Field(..., min_length=1)
    start_line: int = Field(..., ge=1)
    end_line: int = Field(..., ge=1)
    source: FindingSource
    root_cause: str = Field(..., min_length=1)
    impact: str = Field(..., min_length=1)
    suggestion: str = Field(..., min_length=1)
    suggested_diff: Optional[str] = None
    suggested_code: Optional[str] = None
    related_files: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED
    patch_status: Optional[str] = None
