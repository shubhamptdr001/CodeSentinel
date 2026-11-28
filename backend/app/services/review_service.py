"""Review service — coordinates orchestration and SQLite persistence."""
from __future__ import annotations

from typing import Optional

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.review import ReviewRecord
from app.review.orchestrator import ReviewOrchestrator
from app.schemas.finding import Finding, SeverityStatistics
from app.schemas.review import (
    AnalyzerStatus,
    DetectionStatus,
    ReviewRequest,
    ReviewResponse,
    ReviewStatus,
    ReviewSummary,
)


def _record_to_response(record: ReviewRecord) -> ReviewResponse:
    return ReviewResponse(
        review_id=record.review_id,
        language=record.language,
        detection_status=DetectionStatus(record.detection_status),
        detection_confidence=record.detection_confidence,
        status=ReviewStatus(record.status),
        summary=record.summary,
        statistics=SeverityStatistics.model_validate(record.statistics_json),
        findings=[Finding.model_validate(f) for f in record.findings_json],
        analyzer_status=AnalyzerStatus.model_validate(record.analyzer_status_json),
        created_at=record.created_at,
    )


class ReviewService:
    """Application service for executing and retrieving code reviews."""

    def __init__(self, orchestrator: Optional[ReviewOrchestrator] = None) -> None:
        self._orchestrator = orchestrator or ReviewOrchestrator()

    def create_review(self, db: Session, request: ReviewRequest) -> ReviewResponse:
        """Run the review pipeline and persist the result in SQLite."""
        response = self._orchestrator.run(request)

        record = ReviewRecord(
            review_id=response.review_id,
            language=response.language,
            detection_status=response.detection_status.value,
            detection_confidence=response.detection_confidence,
            source_code=request.source_code,
            status=response.status.value,
            summary=response.summary,
            statistics_json=response.statistics.model_dump(mode="json"),
            findings_json=[f.model_dump(mode="json") for f in response.findings],
            analyzer_status_json=response.analyzer_status.model_dump(mode="json"),
            created_at=response.created_at,
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return _record_to_response(record)

    def list_reviews(
        self,
        db: Session,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> list[ReviewSummary]:
        """Return recent reviews ordered newest-first."""
        stmt = (
            select(ReviewRecord)
            .order_by(desc(ReviewRecord.created_at))
            .offset(offset)
            .limit(limit)
        )
        records = db.scalars(stmt).all()
        return [
            ReviewSummary(
                review_id=r.review_id,
                language=r.language,
                status=ReviewStatus(r.status),
                total_findings=int(r.statistics_json.get("total", 0)),
                created_at=r.created_at,
            )
            for r in records
        ]

    def get_review(self, db: Session, review_id: str) -> Optional[ReviewResponse]:
        """Retrieve a single persisted review by ID, or None if not found."""
        record = db.get(ReviewRecord, review_id)
        if record is None:
            return None
        return _record_to_response(record)
