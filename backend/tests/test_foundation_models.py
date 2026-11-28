"""Phase 0 tests for typed domain models and settings."""
from __future__ import annotations

from app.core.config import settings
from app.schemas.errors import ErrorDetail, ErrorEnvelope
from app.schemas.finding import Category, Evidence, Finding, FindingSource, Severity, VerificationStatus
from app.schemas.review import (
    CoverageTier,
    EventType,
    FileRecord,
    Review,
    ReviewCreateRequest,
    ReviewEvent,
    ReviewStage,
    ReviewStatus,
    Symbol,
    SymbolKind,
)


def test_review_lifecycle_models() -> None:
    req = ReviewCreateRequest(repository_url="https://github.com/octocat/Hello-World")
    review = Review(
        repository_url=req.repository_url,
        status=ReviewStatus.QUEUED,
        current_stage=ReviewStage.VALIDATING_URL,
    )
    assert review.status == ReviewStatus.QUEUED
    assert review.current_stage == ReviewStage.VALIDATING_URL


def test_file_symbol_evidence_finding_and_event_models() -> None:
    file_rec = FileRecord(
        relative_path="src/app.py",
        language="python",
        coverage_tier=CoverageTier.DEEP,
        size_bytes=256,
        line_count=12,
    )
    symbol = Symbol(
        symbol_id="sym-1",
        name="run",
        qualified_name="app.run",
        kind=SymbolKind.FUNCTION,
        file_path=file_rec.relative_path,
        start_line=1,
        end_line=10,
        language="python",
    )
    evidence = Evidence(
        evidence_id="ev-1",
        file_path=file_rec.relative_path,
        start_line=3,
        end_line=4,
        excerpt="subprocess.run(cmd, shell=True)",
        source=FindingSource.STATIC_ANALYSIS,
    )
    finding = Finding(
        finding_id="f-1",
        title="Command injection risk",
        severity=Severity.HIGH,
        category=Category.SECURITY,
        confidence=0.92,
        file_path=file_rec.relative_path,
        start_line=3,
        end_line=4,
        source=FindingSource.HYBRID,
        root_cause="Untrusted input passed to shell=True.",
        impact="Allows arbitrary command execution.",
        suggestion="Use argument list with shell=False.",
        evidence=[evidence],
        verification_status=VerificationStatus.VERIFIED,
    )
    event = ReviewEvent(
        review_id="rev-1",
        event_type=EventType.FINDING,
        data=finding.model_dump(mode="json"),
    )
    err = ErrorEnvelope(error=ErrorDetail(code="INVALID_URL", message="Not a public GitHub URL"))

    assert symbol.kind == SymbolKind.FUNCTION
    assert finding.verification_status == VerificationStatus.VERIFIED
    assert event.event_type == EventType.FINDING
    assert err.error.code == "INVALID_URL"


def test_settings_resource_limits_positive() -> None:
    assert settings.max_repository_bytes > 0
    assert settings.max_file_bytes > 0
    assert settings.max_file_count > 0
    assert settings.review_timeout_seconds > 0
