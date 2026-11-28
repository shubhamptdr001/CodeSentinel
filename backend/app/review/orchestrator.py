"""Review orchestrator — coordinates detection, static analysis, AI review,
validation, deduplication, statistics, and response construction.

Independent of FastAPI request/response objects and database sessions.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional
import uuid

from app.ai.base import (
    AIInvalidOutputError,
    AIProviderError,
    AITimeoutError,
    AIUnavailableError,
    BaseAIProvider,
)
from app.ai.gemini_provider import GeminiAIProvider
from app.analyzers import registry
from app.core.config import settings
from app.detection.language_detector import check_language_mismatch, detect_language
from app.review.deduplicator import deduplicate_findings
from app.review.finding_validator import validate_findings
from app.schemas.finding import Finding, SeverityStatistics
from app.schemas.review import (
    AnalyzerAvailability,
    AnalyzerStatus,
    DetectionStatus,
    ReviewRequest,
    ReviewResponse,
    ReviewStatus,
)

logger = logging.getLogger(__name__)


class SourceTooLargeError(ValueError):
    """Raised when submitted source code exceeds MAX_SOURCE_BYTES."""


class EmptySourceError(ValueError):
    """Raised when submitted source code is empty or whitespace-only."""


class LanguageMismatchError(ValueError):
    """Raised when explicitly selected language conflicts with submitted code."""


class ReviewOrchestrator:
    """Runs the full code review pipeline for a single ReviewRequest."""

    def __init__(self, ai_provider: Optional[BaseAIProvider] = None) -> None:
        self._ai_provider = ai_provider or GeminiAIProvider()

    def run(self, request: ReviewRequest) -> ReviewResponse:
        """Execute language detection, static analysis, AI review, and aggregation."""
        source_code = request.source_code
        if not source_code or not source_code.strip():
            raise EmptySourceError("Source code must not be empty.")

        source_bytes = len(source_code.encode("utf-8"))
        if source_bytes > settings.max_source_bytes:
            raise SourceTooLargeError(
                f"Source code size ({source_bytes} bytes) exceeds maximum allowed "
                f"({settings.max_source_bytes} bytes)."
            )

        # 1. Language detection & mismatch check
        if request.language is not None:
            mismatch = check_language_mismatch(source_code, request.language)
            if mismatch is not None:
                raise LanguageMismatchError(
                    f"Selected language is '{request.language.value}', but the "
                    f"submitted code appears to be '{mismatch.value}'. "
                    f"Please select '{mismatch.value}' or use Auto-detect."
                )

        detection = detect_language(
            source_code,
            explicit_language=request.language,
            filename=request.filename,
        )

        if detection.status == DetectionStatus.AMBIGUOUS or detection.language is None:
            return ReviewResponse(
                review_id=str(uuid.uuid4()),
                language=None,
                detection_status=DetectionStatus.AMBIGUOUS,
                detection_confidence=round(detection.confidence, 4),
                status=ReviewStatus.FAILED,
                summary=(
                    "Could not determine the programming language with sufficient "
                    "confidence. Please select a supported language manually "
                    "(python, cpp, java, javascript)."
                ),
                statistics=SeverityStatistics(),
                findings=[],
                analyzer_status=AnalyzerStatus(
                    static=AnalyzerAvailability.SKIPPED,
                    ai=AnalyzerAvailability.SKIPPED,
                ),
                created_at=datetime.now(timezone.utc),
            )

        language = detection.language

        # 2. Static analysis via registry
        static_findings: list[Finding] = []
        static_status = AnalyzerAvailability.UNAVAILABLE
        analyzer = registry.get(language)
        if analyzer is not None:
            static_result = analyzer.analyze(source_code)
            static_status = static_result.availability
            static_findings = static_result.findings
        else:
            logger.warning("No static analyzer registered for %s", language.value)

        # 3. AI review
        ai_findings: list[Finding] = []
        ai_summary: Optional[str] = None
        ai_status = AnalyzerAvailability.UNAVAILABLE
        ai_error_note: Optional[str] = None

        try:
            ai_result = self._ai_provider.review(
                source_code,
                language,
                static_findings=static_findings,
            )
            ai_findings = ai_result.findings
            ai_summary = ai_result.summary
            ai_status = AnalyzerAvailability.OK
        except AIUnavailableError as exc:
            ai_status = AnalyzerAvailability.UNAVAILABLE
            ai_error_note = str(exc)
        except AITimeoutError as exc:
            ai_status = AnalyzerAvailability.TIMEOUT
            ai_error_note = str(exc)
        except (AIInvalidOutputError, AIProviderError) as exc:
            ai_status = AnalyzerAvailability.ERROR
            ai_error_note = str(exc)

        # 4. Validate + deduplicate + compute statistics
        validated = validate_findings(static_findings + ai_findings, source_code)
        merged_findings = deduplicate_findings(validated)
        stats = SeverityStatistics.from_findings(merged_findings)

        # 5. Determine overall review status & honest summary
        static_ok = static_status == AnalyzerAvailability.OK
        ai_ok = ai_status == AnalyzerAvailability.OK

        if static_ok and ai_ok:
            overall_status = ReviewStatus.COMPLETE
        elif static_ok or ai_ok:
            overall_status = ReviewStatus.PARTIAL
        else:
            overall_status = ReviewStatus.FAILED

        summary = self._build_summary(
            language_name=language.value,
            overall_status=overall_status,
            static_status=static_status,
            ai_status=ai_status,
            ai_summary=ai_summary,
            ai_error_note=ai_error_note,
            stats=stats,
        )

        return ReviewResponse(
            review_id=str(uuid.uuid4()),
            language=language.value,
            detection_status=detection.status,
            detection_confidence=round(detection.confidence, 4),
            status=overall_status,
            summary=summary,
            statistics=stats,
            findings=merged_findings,
            analyzer_status=AnalyzerStatus(static=static_status, ai=ai_status),
            created_at=datetime.now(timezone.utc),
        )

    @staticmethod
    def _build_summary(
        *,
        language_name: str,
        overall_status: ReviewStatus,
        static_status: AnalyzerAvailability,
        ai_status: AnalyzerAvailability,
        ai_summary: Optional[str],
        ai_error_note: Optional[str],
        stats: SeverityStatistics,
    ) -> str:
        notes: list[str] = []
        if static_status != AnalyzerAvailability.OK:
            notes.append(f"Static analysis status: {static_status.value}.")
        if ai_status != AnalyzerAvailability.OK:
            notes.append(
                f"AI review status: {ai_status.value}"
                + (f" ({ai_error_note})" if ai_error_note else ".")
            )

        if overall_status == ReviewStatus.FAILED:
            return (
                f"Review failed for {language_name}: neither static analysis nor AI "
                f"review could complete. {' '.join(notes)}".strip()
            )

        if ai_summary:
            prefix = f"{ai_summary}"
            return f"{prefix} {' '.join(notes)}".strip() if notes else prefix

        if stats.total == 0:
            base = (
                f"Static analysis for {language_name} reported 0 issues. "
                "Note: absence of static findings does not guarantee the code is bug-free."
            )
        else:
            base = (
                f"Static analysis for {language_name} identified {stats.total} "
                f"finding(s) (critical={stats.critical}, high={stats.high}, "
                f"medium={stats.medium}, low={stats.low}, info={stats.info})."
            )
        return f"{base} {' '.join(notes)}".strip() if notes else base
