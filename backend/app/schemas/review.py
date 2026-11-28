"""Repository, file inventory, symbol, review, and SSE event schemas."""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional
import uuid

from pydantic import BaseModel, Field

from app.schemas.finding import Finding


class ReviewStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ReviewStage(str, Enum):
    VALIDATING_URL = "validating_url"
    RESOLVING_METADATA = "resolving_metadata"
    ACQUIRING_SNAPSHOT = "acquiring_snapshot"
    INVENTORYING = "inventorying"
    PARSING_GRAPH = "parsing_graph"
    INDEXING_RAG = "indexing_rag"
    ANALYZING = "analyzing"
    INVESTIGATING = "investigating"
    VALIDATING_FINDINGS = "validating_findings"
    PERSISTING = "persisting"
    CLEANUP = "cleanup"


class CoverageTier(str, Enum):
    DEEP = "deep"
    PARTIAL = "partial"
    INVENTORY_ONLY = "inventory_only"


class FileRecord(BaseModel):
    """Metadata for a single file discovered in the repository snapshot."""

    relative_path: str = Field(..., min_length=1)
    language: Optional[str] = None
    coverage_tier: CoverageTier = CoverageTier.INVENTORY_ONLY
    size_bytes: int = Field(..., ge=0)
    line_count: int = Field(default=0, ge=0)
    sha256: Optional[str] = None


class SymbolKind(str, Enum):
    MODULE = "module"
    CLASS = "class"
    FUNCTION = "function"
    METHOD = "method"
    INTERFACE = "interface"
    VARIABLE = "variable"
    IMPORT = "import"


class Symbol(BaseModel):
    """Parsed code symbol extracted from a repository file."""

    symbol_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    qualified_name: str = Field(..., min_length=1)
    kind: SymbolKind
    file_path: str = Field(..., min_length=1)
    start_line: int = Field(..., ge=1)
    end_line: int = Field(..., ge=1)
    language: str = Field(..., min_length=1)
    signature: Optional[str] = None


class EventType(str, Enum):
    STAGE = "review.stage"
    METADATA = "review.metadata"
    COVERAGE = "review.coverage"
    FINDING = "review.finding"
    WARNING = "review.warning"
    COMPLETED = "review.completed"
    FAILED = "review.failed"
    CANCELLED = "review.cancelled"


class ReviewEvent(BaseModel):
    """Server-Sent Event payload emitted during a repository review."""

    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    review_id: str
    event_type: EventType
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    data: dict[str, Any] = Field(default_factory=dict)


class ReviewCreateRequest(BaseModel):
    """Request body for POST /api/reviews."""

    repository_url: str = Field(..., min_length=1, max_length=500)


class ReviewCreateResponse(BaseModel):
    """Immediate 202/200 response for POST /api/reviews."""

    review_id: str
    status: ReviewStatus = ReviewStatus.QUEUED


class Review(BaseModel):
    """Full persisted repository review model."""

    review_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    repository_url: str
    owner: Optional[str] = None
    repo: Optional[str] = None
    default_branch: Optional[str] = None
    commit_sha: Optional[str] = None
    status: ReviewStatus = ReviewStatus.QUEUED
    current_stage: Optional[ReviewStage] = None
    files_indexed: int = 0
    files_skipped: int = 0
    languages: dict[str, int] = Field(default_factory=dict)
    analyzers_run: list[str] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None
