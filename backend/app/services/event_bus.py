"""Persistent + in-memory SSE event bus supporting Last-Event-ID replay."""
from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import AsyncIterator
import json
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import ReviewEventORM
from app.schemas.review import EventType, ReviewEvent

_TERMINAL_EVENTS = {
    EventType.COMPLETED.value,
    EventType.FAILED.value,
    EventType.CANCELLED.value,
}


class ReviewEventBus:
    """Publishes ReviewEvents to SQLite and streams them to live SSE subscribers."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory
        self._subscribers: dict[str, set[asyncio.Queue[tuple[int, ReviewEvent]]]] = defaultdict(set)

    def publish(self, review_id: str, event: ReviewEvent) -> int:
        with self._session_factory() as db:
            row = ReviewEventORM(
                event_id=event.event_id,
                review_id=review_id,
                event_type=event.event_type.value,
                timestamp=event.timestamp,
                data_json=json.dumps(event.data),
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            seq = row.seq

        for q in list(self._subscribers.get(review_id, set())):
            q.put_nowait((seq, event))
        return seq

    async def stream(
        self,
        review_id: str,
        *,
        last_event_seq: Optional[int] = None,
    ) -> AsyncIterator[tuple[int, ReviewEvent]]:
        queue: asyncio.Queue[tuple[int, ReviewEvent]] = asyncio.Queue()
        self._subscribers[review_id].add(queue)
        last_seen_seq = last_event_seq or 0

        try:
            # 1. Replay persisted events after last_event_seq
            with self._session_factory() as db:
                stmt = (
                    select(ReviewEventORM)
                    .where(
                        ReviewEventORM.review_id == review_id,
                        ReviewEventORM.seq > last_seen_seq,
                    )
                    .order_by(ReviewEventORM.seq.asc())
                )
                rows = db.scalars(stmt).all()

            for row in rows:
                ev = ReviewEvent(
                    event_id=row.event_id,
                    review_id=row.review_id,
                    event_type=EventType(row.event_type),
                    timestamp=row.timestamp,
                    data=json.loads(row.data_json or "{}"),
                )
                last_seen_seq = max(last_seen_seq, row.seq)
                yield row.seq, ev
                if row.event_type in _TERMINAL_EVENTS:
                    return

            # 2. Stream live events until terminal event
            while True:
                seq, ev = await queue.get()
                if seq <= last_seen_seq:
                    continue
                last_seen_seq = seq
                yield seq, ev
                if ev.event_type.value in _TERMINAL_EVENTS:
                    return
        finally:
            self._subscribers[review_id].discard(queue)
            if not self._subscribers[review_id]:
                self._subscribers.pop(review_id, None)
