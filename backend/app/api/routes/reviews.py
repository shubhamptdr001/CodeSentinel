"""Review creation, status, findings, file content, cancel, and SSE streaming routes."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
from pathlib import PurePosixPath
from typing import Any, Optional
import uuid

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.db.models import FindingORM, ReviewFileORM, ReviewORM
from app.db.session import SessionLocal, get_db
from app.schemas.review import (
    EventType,
    ReviewCreateRequest,
    ReviewCreateResponse,
    ReviewEvent,
    ReviewStatus,
)
from app.services.event_bus import ReviewEventBus
from app.services.github.url_validator import InvalidGitHubURLError, validate_github_url
from app.services.review_orchestrator import ReviewOrchestrator

logger = get_logger(__name__)

router = APIRouter(prefix="/reviews", tags=["reviews"])


def _error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
    )


def _validate_review_id(review_id: str) -> Optional[str]:
    try:
        return str(uuid.UUID(review_id))
    except ValueError:
        return None


def _normalize_relative_path(raw_path: str) -> Optional[str]:
    cleaned = raw_path.strip().replace("\\", "/")
    if not cleaned or cleaned.startswith("/") or ":" in cleaned.split("/")[0]:
        return None
    parts = PurePosixPath(cleaned).parts
    if any(p in ("..", ".", "") for p in parts):
        return None
    return "/".join(parts)


def _get_event_bus(request: Request) -> ReviewEventBus:
    bus: Optional[ReviewEventBus] = getattr(request.app.state, "event_bus", None)
    if bus is None:
        bus = ReviewEventBus(SessionLocal)
        request.app.state.event_bus = bus
    return bus


def _get_orchestrator(request: Request) -> ReviewOrchestrator:
    orch: Optional[ReviewOrchestrator] = getattr(request.app.state, "orchestrator", None)
    if orch is None:
        orch = ReviewOrchestrator(
            session_factory=SessionLocal,
            event_bus=_get_event_bus(request),
        )
        request.app.state.orchestrator = orch
    return orch


@router.post("", response_model=ReviewCreateResponse, status_code=202)
async def create_review(
    payload: ReviewCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> Any:
    try:
        owner, repo = validate_github_url(payload.repository_url)
    except InvalidGitHubURLError as exc:
        return _error_response(400, "INVALID_REPOSITORY_URL", str(exc))

    canonical_url = f"https://github.com/{owner}/{repo}"
    review_id = str(uuid.uuid4())
    row = ReviewORM(
        review_id=review_id,
        repository_url=canonical_url,
        owner=owner,
        repo=repo,
        status=ReviewStatus.QUEUED.value,
    )
    db.add(row)
    db.commit()

    orchestrator = _get_orchestrator(request)
    task = asyncio.create_task(orchestrator.run_review(review_id, canonical_url))
    tasks: set[asyncio.Task[None]] = getattr(request.app.state, "review_tasks", set())
    tasks.add(task)
    task.add_done_callback(tasks.discard)
    request.app.state.review_tasks = tasks

    return ReviewCreateResponse(review_id=review_id, status=ReviewStatus.QUEUED)


@router.get("/{review_id}")
def get_review_status(
    review_id: str,
    db: Session = Depends(get_db),
) -> Any:
    valid_id = _validate_review_id(review_id)
    if not valid_id:
        return _error_response(400, "INVALID_REVIEW_ID", "Review ID must be a valid UUID.")
    row = db.get(ReviewORM, valid_id)
    if row is None:
        return _error_response(404, "REVIEW_NOT_FOUND", "Review not found.")

    return {
        "review_id": row.review_id,
        "repository_url": row.repository_url,
        "owner": row.owner,
        "repo": row.repo,
        "default_branch": row.default_branch,
        "commit_sha": row.commit_sha,
        "status": row.status,
        "current_stage": row.current_stage,
        "progress": row.progress,
        "coverage": json.loads(row.coverage_json or "{}"),
        "warnings": json.loads(row.warnings_json or "[]"),
        "error": (
            {"code": row.error_code, "message": row.error_message}
            if row.error_code
            else None
        ),
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "completed_at": row.completed_at.isoformat() if row.completed_at else None,
    }


@router.get("/{review_id}/events")
async def stream_review_events(
    review_id: str,
    request: Request,
    last_event_id: Optional[str] = Header(default=None, alias="Last-Event-ID"),
    db: Session = Depends(get_db),
) -> Any:
    valid_id = _validate_review_id(review_id)
    if not valid_id:
        return _error_response(400, "INVALID_REVIEW_ID", "Review ID must be a valid UUID.")
    if db.get(ReviewORM, valid_id) is None:
        return _error_response(404, "REVIEW_NOT_FOUND", "Review not found.")

    last_seq: Optional[int] = None
    if last_event_id:
        try:
            last_seq = int(last_event_id)
        except ValueError:
            last_seq = None

    bus = _get_event_bus(request)

    async def _event_generator():
        async for seq, event in bus.stream(valid_id, last_event_seq=last_seq):
            if await request.is_disconnected():
                break
            payload = event.model_dump(mode="json")
            yield (
                f"id: {seq}\n"
                f"event: {event.event_type.value}\n"
                f"data: {json.dumps(payload)}\n\n"
            )

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/{review_id}/findings")
def list_review_findings(
    review_id: str,
    severity: Optional[str] = Query(default=None),
    language: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> Any:
    valid_id = _validate_review_id(review_id)
    if not valid_id:
        return _error_response(400, "INVALID_REVIEW_ID", "Review ID must be a valid UUID.")
    if db.get(ReviewORM, valid_id) is None:
        return _error_response(404, "REVIEW_NOT_FOUND", "Review not found.")

    file_langs: dict[str, str] = {}
    if language:
        file_rows = db.scalars(
            select(ReviewFileORM).where(ReviewFileORM.review_id == valid_id)
        ).all()
        file_langs = {fr.relative_path: fr.language for fr in file_rows}

    stmt = select(FindingORM).where(FindingORM.review_id == valid_id)
    if severity:
        stmt = stmt.where(FindingORM.severity == severity.upper())
    rows = db.scalars(stmt).all()

    findings: list[dict[str, Any]] = []
    for row in rows:
        if language and file_langs.get(row.file_path) != language.lower():
            continue
        findings.append(json.loads(row.payload_json))

    return {"review_id": valid_id, "findings": findings}


@router.get("/{review_id}/files")
def list_review_files(
    review_id: str,
    db: Session = Depends(get_db),
) -> Any:
    valid_id = _validate_review_id(review_id)
    if not valid_id:
        return _error_response(400, "INVALID_REVIEW_ID", "Review ID must be a valid UUID.")
    if db.get(ReviewORM, valid_id) is None:
        return _error_response(404, "REVIEW_NOT_FOUND", "Review not found.")

    rows = db.scalars(
        select(ReviewFileORM)
        .where(ReviewFileORM.review_id == valid_id)
        .order_by(ReviewFileORM.relative_path.asc())
    ).all()
    return {
        "review_id": valid_id,
        "files": [
            {
                "relative_path": r.relative_path,
                "language": r.language,
                "coverage_tier": r.coverage_tier,
                "size_bytes": r.size_bytes,
                "line_count": r.line_count,
            }
            for r in rows
        ],
    }


@router.get("/{review_id}/files/content")
def get_review_file_content(
    review_id: str,
    path: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
) -> Any:
    valid_id = _validate_review_id(review_id)
    if not valid_id:
        return _error_response(400, "INVALID_REVIEW_ID", "Review ID must be a valid UUID.")
    if db.get(ReviewORM, valid_id) is None:
        return _error_response(404, "REVIEW_NOT_FOUND", "Review not found.")

    rel_path = _normalize_relative_path(path)
    if rel_path is None:
        return _error_response(400, "INVALID_FILE_PATH", "File path must be a safe relative path.")

    row = db.scalar(
        select(ReviewFileORM).where(
            ReviewFileORM.review_id == valid_id,
            ReviewFileORM.relative_path == rel_path,
        )
    )
    if row is None:
        return _error_response(404, "FILE_NOT_FOUND", f"File not found in review: {rel_path}")

    return {
        "review_id": valid_id,
        "file_path": row.relative_path,
        "language": row.language,
        "line_count": row.line_count,
        "content": row.content,
    }


@router.post("/{review_id}/cancel")
def cancel_review(
    review_id: str,
    request: Request,
    db: Session = Depends(get_db),
) -> Any:
    valid_id = _validate_review_id(review_id)
    if not valid_id:
        return _error_response(400, "INVALID_REVIEW_ID", "Review ID must be a valid UUID.")
    row = db.get(ReviewORM, valid_id)
    if row is None:
        return _error_response(404, "REVIEW_NOT_FOUND", "Review not found.")

    if row.status in {
        ReviewStatus.COMPLETED.value,
        ReviewStatus.PARTIAL.value,
        ReviewStatus.FAILED.value,
        ReviewStatus.CANCELLED.value,
    }:
        return {"review_id": valid_id, "status": row.status}

    was_queued = row.status == ReviewStatus.QUEUED.value
    row.cancel_requested = True
    if was_queued:
        row.status = ReviewStatus.CANCELLED.value
        row.completed_at = datetime.now(timezone.utc)
    db.commit()

    if was_queued:
        bus = _get_event_bus(request)
        bus.publish(
            valid_id,
            ReviewEvent(
                review_id=valid_id,
                event_type=EventType.CANCELLED,
                data={"status": ReviewStatus.CANCELLED.value},
            ),
        )

    return {"review_id": valid_id, "status": row.status, "cancel_requested": True}
