"""Review API routes.

Endpoints:
- POST /api/v1/review
- GET  /api/v1/reviews
- GET  /api/v1/reviews/{review_id}
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.review.orchestrator import EmptySourceError, LanguageMismatchError, SourceTooLargeError
from app.schemas.errors import ErrorDetail
from app.schemas.review import ReviewRequest, ReviewResponse, ReviewSummary
from app.services.review_service import ReviewService

router = APIRouter()


def get_review_service() -> ReviewService:
    """Dependency provider for ReviewService (easily overridable in tests)."""
    return ReviewService()


@router.post(
    "/review",
    response_model=ReviewResponse,
    responses={
        400: {"model": ErrorDetail},
        413: {"model": ErrorDetail},
    },
    summary="Submit source code for static + AI review",
)
async def create_review(
    payload: ReviewRequest,
    db: Session = Depends(get_db),
    service: ReviewService = Depends(get_review_service),
) -> ReviewResponse:
    """Execute static analysis and AI review on submitted source code."""
    try:
        return await run_in_threadpool(service.create_review, db, payload)
    except SourceTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(exc),
        ) from exc
    except (EmptySourceError, LanguageMismatchError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get(
    "/reviews",
    response_model=list[ReviewSummary],
    summary="List recent code reviews",
)
def list_reviews(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    service: ReviewService = Depends(get_review_service),
) -> list[ReviewSummary]:
    """Return a paginated list of past code reviews, newest first."""
    return service.list_reviews(db, limit=limit, offset=offset)


@router.get(
    "/reviews/{review_id}",
    response_model=ReviewResponse,
    responses={404: {"model": ErrorDetail}},
    summary="Get a single review by ID",
)
def get_review(
    review_id: str,
    db: Session = Depends(get_db),
    service: ReviewService = Depends(get_review_service),
) -> ReviewResponse:
    """Fetch full details for a previously persisted review."""
    review = service.get_review(db, review_id)
    if review is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Review '{review_id}' not found.",
        )
    return review
