"""End-to-end API, SSE streaming, path validation, and cancellation tests."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import shutil
import tempfile
from typing import Any

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.interfaces import RepoMetadata
from app.db.base import Base
import app.db.models  # noqa: F401
from app.db.session import get_db
from app.investigation.models import (
    InvestigationCandidate,
    InvestigationEvidenceRef,
    InvestigationResponse,
)
from app.main import create_app
from app.rag.embeddings import DeterministicHashEmbeddingProvider
from app.rag.vector_store import ChromaVectorStore
from app.services.event_bus import ReviewEventBus
from app.services.github.url_validator import validate_github_url
from app.services.review_orchestrator import ReviewOrchestrator


class _FakeRepoProvider:
    def __init__(self, fixture_dir: Path) -> None:
        self._fixture_dir = fixture_dir

    def validate_url(self, repository_url: str) -> tuple[str, str]:
        return validate_github_url(repository_url)

    async def resolve_metadata(self, owner: str, repo: str) -> RepoMetadata:
        return RepoMetadata(
            owner=owner,
            repo=repo,
            default_branch="main",
            commit_sha="deadbeef" * 5,
            size_kb=10,
        )

    async def acquire_snapshot(self, owner: str, repo: str, commit_sha: str) -> Path:
        tmp = Path(tempfile.mkdtemp(prefix="cs_test_snap_"))
        shutil.copytree(self._fixture_dir, tmp / "repo")
        return tmp / "repo"

    def cleanup_snapshot(self, workspace_path: Path) -> None:
        if workspace_path.parent.exists():
            shutil.rmtree(workspace_path.parent, ignore_errors=True)


class _FakeLLMProvider:
    def is_configured(self) -> bool:
        return True

    def generate_structured(
        self,
        system_instruction: str,
        prompt: str,
        response_schema: type[Any],
    ) -> InvestigationResponse:
        return InvestigationResponse(
            candidates=[
                InvestigationCandidate(
                    title="Arbitrary code execution via eval() in handler",
                    severity="HIGH",
                    category="SECURITY",
                    confidence=0.92,
                    file_path="src/app.py",
                    start_line=1,
                    end_line=2,
                    root_cause="run_expr passes raw input to eval().",
                    impact="Allows arbitrary Python execution.",
                    preconditions="Untrusted payload reaches run_expr.",
                    counter_evidence="None.",
                    suggestion="Use ast.literal_eval().",
                    evidence=[
                        InvestigationEvidenceRef(
                            file_path="src/app.py",
                            start_line=2,
                            end_line=2,
                            excerpt="return eval(expr)",
                        )
                    ],
                )
            ]
        )


def _create_test_client(tmp_path: Path, fixture_dir: Path) -> tuple[TestClient, Any]:
    db_path = tmp_path / "test_reviews.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    app = create_app()

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    bus = ReviewEventBus(session_factory)
    app.state.event_bus = bus
    app.state.orchestrator = ReviewOrchestrator(
        session_factory=session_factory,
        event_bus=bus,
        repo_provider=_FakeRepoProvider(fixture_dir),
        llm_provider=_FakeLLMProvider(),
        embedding_provider=DeterministicHashEmbeddingProvider(dim=64),
        vector_store=ChromaVectorStore(ephemeral=True, collection_name="test_api_sse"),
    )
    return TestClient(app), engine


def test_create_review_rejects_unsafe_url(tmp_path: Path) -> None:
    fixture = tmp_path / "fixture"
    fixture.mkdir()
    client, engine = _create_test_client(tmp_path, fixture)
    try:
        res = client.post("/api/reviews", json={"repository_url": "https://127.0.0.1/a/b"})
        assert res.status_code == 400
        assert res.json()["error"]["code"] == "INVALID_REPOSITORY_URL"

        bad_id = client.get("/api/reviews/not-a-uuid")
        assert bad_id.status_code == 400
        assert bad_id.json()["error"]["code"] == "INVALID_REVIEW_ID"
    finally:
        engine.dispose()


def test_end_to_end_review_sse_findings_and_file_content(tmp_path: Path) -> None:
    fixture = tmp_path / "fixture"
    (fixture / "src").mkdir(parents=True)
    (fixture / "src" / "app.py").write_text(
        "def run_expr(expr: str):\n    return eval(expr)\n",
        encoding="utf-8",
    )

    client, engine = _create_test_client(tmp_path, fixture)
    try:
        create_res = client.post(
            "/api/reviews",
            json={"repository_url": "https://github.com/octocat/Hello-World"},
        )
        assert create_res.status_code == 202
        review_id = create_res.json()["review_id"]

        # Stream SSE events until terminal event
        events: list[tuple[str, dict[str, Any]]] = []
        with client.stream("GET", f"/api/reviews/{review_id}/events") as stream_res:
            assert stream_res.status_code == 200
            current_event = ""
            for line in stream_res.iter_lines():
                if line.startswith("event: "):
                    current_event = line[7:].strip()
                elif line.startswith("data: "):
                    payload = json.loads(line[6:])
                    events.append((current_event, payload))
                    if current_event in {"review.completed", "review.failed", "review.cancelled"}:
                        break

        event_names = [e[0] for e in events]
        assert "review.stage" in event_names
        assert "review.metadata" in event_names
        assert "review.coverage" in event_names
        assert "review.finding" in event_names
        assert "review.completed" in event_names

        # Check status endpoint
        status_res = client.get(f"/api/reviews/{review_id}")
        assert status_res.status_code == 200
        status_data = status_res.json()
        assert status_data["commit_sha"] == "deadbeef" * 5
        assert status_data["coverage"]["indexed_files"] == 1

        # Check findings & filters
        findings_res = client.get(f"/api/reviews/{review_id}/findings?severity=HIGH&language=python")
        assert findings_res.status_code == 200
        findings = findings_res.json()["findings"]
        assert len(findings) >= 1
        assert findings[0]["file_path"] == "src/app.py"

        # Check files & safe content endpoint
        files_res = client.get(f"/api/reviews/{review_id}/files")
        assert files_res.status_code == 200
        assert files_res.json()["files"][0]["relative_path"] == "src/app.py"

        content_res = client.get(
            f"/api/reviews/{review_id}/files/content",
            params={"path": "src/app.py"},
        )
        assert content_res.status_code == 200
        assert "return eval(expr)" in content_res.json()["content"]

        # Path traversal rejected
        trav_res = client.get(
            f"/api/reviews/{review_id}/files/content",
            params={"path": "../../etc/passwd"},
        )
        assert trav_res.status_code == 400
        assert trav_res.json()["error"]["code"] == "INVALID_FILE_PATH"
    finally:
        engine.dispose()


@pytest.mark.asyncio
async def test_cancel_queued_review_emits_cancelled_event(tmp_path: Path) -> None:
    db_path = tmp_path / "test_cancel.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    app = create_app()

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    bus = ReviewEventBus(session_factory)
    app.state.event_bus = bus

    class _SlowOrch:
        async def run_review(self, review_id: str, repository_url: str) -> None:
            await asyncio.sleep(0.2)

    app.state.orchestrator = _SlowOrch()
    client = TestClient(app)
    try:
        res = client.post("/api/reviews", json={"repository_url": "https://github.com/octocat/Hello-World"})
        rid = res.json()["review_id"]
        cancel_res = client.post(f"/api/reviews/{rid}/cancel")
        assert cancel_res.status_code == 200
        assert cancel_res.json()["status"] == "cancelled"
    finally:
        engine.dispose()
