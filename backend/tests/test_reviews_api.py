"""End-to-end tests for the review orchestrator, SQLite persistence, and API."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.ai.base import (
    AIInvalidOutputError,
    AIReviewResult,
    AITimeoutError,
    AIUnavailableError,
    BaseAIProvider,
)
from app.api.routes.reviews import get_review_service
from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.review.orchestrator import ReviewOrchestrator
from app.schemas.finding import Category, Finding, Severity, Source
from app.schemas.review import AnalyzerAvailability, DetectionStatus, ReviewStatus, SupportedLanguage
from app.services.review_service import ReviewService


class _SuccessAIProvider(BaseAIProvider):
    def is_configured(self) -> bool:
        return True

    def review(self, source_code, language, static_findings=None) -> AIReviewResult:
        return AIReviewResult(
            summary=f"AI reviewed {language.value} snippet.",
            findings=[
                Finding(
                    title="Division by zero risk",
                    severity=Severity.HIGH,
                    category=Category.BUG,
                    line=2,
                    source=Source.AI_ANALYSIS,
                    description="Denominator is not validated.",
                    suggestion="Check denominator != 0.",
                    suggested_code="if b == 0: raise ValueError('zero')",
                )
            ],
        )


class _FailingAIProvider(BaseAIProvider):
    def __init__(self, exc: Exception) -> None:
        self._exc = exc

    def is_configured(self) -> bool:
        return False

    def review(self, source_code, language, static_findings=None) -> AIReviewResult:
        raise self._exc


@pytest.fixture()
def isolated_client(tmp_path: Path):
    """Create a FastAPI TestClient backed by an isolated temporary SQLite DB."""
    db_file = tmp_path / "test_reviews.db"
    test_engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    TestingSessionLocal = sessionmaker(
        bind=test_engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    Base.metadata.create_all(bind=test_engine)

    app = create_app()

    def _override_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def _make_client(ai_provider: BaseAIProvider) -> TestClient:
        service = ReviewService(orchestrator=ReviewOrchestrator(ai_provider=ai_provider))
        app.dependency_overrides[get_db] = _override_db
        app.dependency_overrides[get_review_service] = lambda: service
        return TestClient(app)

    yield _make_client
    app.dependency_overrides.clear()
    test_engine.dispose()


class TestReviewEndToEnd:
    def test_full_review_complete_and_persisted(self, isolated_client):
        client = isolated_client(_SuccessAIProvider())
        code = "import os\ndef div(a, b):\n    return a / b\n"

        resp = client.post(
            "/api/v1/review",
            json={"source_code": code, "language": "python"},
        )
        assert resp.status_code == 200
        data = resp.json()

        assert data["language"] == "python"
        assert data["detection_status"] == DetectionStatus.EXPLICIT.value
        assert data["status"] == ReviewStatus.COMPLETE.value
        assert data["analyzer_status"]["static"] == AnalyzerAvailability.OK.value
        assert data["analyzer_status"]["ai"] == AnalyzerAvailability.OK.value
        assert data["statistics"]["total"] == len(data["findings"])
        assert data["statistics"]["total"] >= 2  # Ruff F401 + AI bug

        review_id = data["review_id"]

        # Verify GET /api/v1/reviews lists the review
        list_resp = client.get("/api/v1/reviews")
        assert list_resp.status_code == 200
        items = list_resp.json()
        assert len(items) == 1
        assert items[0]["review_id"] == review_id
        assert items[0]["total_findings"] == data["statistics"]["total"]

        # Verify GET /api/v1/reviews/{review_id} returns exact match
        detail_resp = client.get(f"/api/v1/reviews/{review_id}")
        assert detail_resp.status_code == 200
        assert detail_resp.json()["review_id"] == review_id
        assert detail_resp.json()["summary"] == data["summary"]

    def test_get_unknown_review_returns_404(self, isolated_client):
        client = isolated_client(_SuccessAIProvider())
        resp = client.get("/api/v1/reviews/nonexistent-id")
        assert resp.status_code == 404

    def test_partial_when_ai_unavailable(self, isolated_client):
        client = isolated_client(_FailingAIProvider(AIUnavailableError("No key")))
        resp = client.post(
            "/api/v1/review",
            json={"source_code": "import os\nx = 1\n", "language": "python"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == ReviewStatus.PARTIAL.value
        assert data["analyzer_status"]["static"] == AnalyzerAvailability.OK.value
        assert data["analyzer_status"]["ai"] == AnalyzerAvailability.UNAVAILABLE.value
        assert data["statistics"]["total"] >= 1

    def test_partial_when_ai_invalid_json(self, isolated_client):
        client = isolated_client(_FailingAIProvider(AIInvalidOutputError("Bad JSON")))
        resp = client.post(
            "/api/v1/review",
            json={"source_code": "def ok():\n    return 1\n", "language": "python"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == ReviewStatus.PARTIAL.value
        assert data["analyzer_status"]["ai"] == AnalyzerAvailability.ERROR.value
        assert "bug-free" in data["summary"].lower()

    def test_partial_when_static_unavailable_and_ai_ok(self, isolated_client):
        client = isolated_client(_SuccessAIProvider())
        with patch("app.analyzers.cpp_analyzer._resolve_clang_tidy", return_value="missing_clang_tidy"):
            resp = client.post(
                "/api/v1/review",
                json={"source_code": "int main() {\n  return 0;\n}\n", "language": "cpp"},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == ReviewStatus.PARTIAL.value
        assert data["analyzer_status"]["static"] == AnalyzerAvailability.UNAVAILABLE.value
        assert data["analyzer_status"]["ai"] == AnalyzerAvailability.OK.value

    def test_failed_when_both_static_and_ai_fail(self, isolated_client):
        client = isolated_client(_FailingAIProvider(AITimeoutError("Timed out")))
        with patch("app.analyzers.cpp_analyzer._resolve_clang_tidy", return_value="missing_clang_tidy"):
            resp = client.post(
                "/api/v1/review",
                json={"source_code": "int main() { return 0; }\n", "language": "cpp"},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == ReviewStatus.FAILED.value
        assert data["analyzer_status"]["static"] == AnalyzerAvailability.UNAVAILABLE.value
        assert data["analyzer_status"]["ai"] == AnalyzerAvailability.TIMEOUT.value

    def test_ambiguous_language_returns_ambiguous_status(self, isolated_client):
        client = isolated_client(_SuccessAIProvider())
        resp = client.post(
            "/api/v1/review",
            json={"source_code": "asdfgh qwerty 12345"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["detection_status"] == DetectionStatus.AMBIGUOUS.value
        assert data["language"] is None
        assert data["status"] == ReviewStatus.FAILED.value
        assert data["analyzer_status"]["static"] == AnalyzerAvailability.SKIPPED.value
        assert data["analyzer_status"]["ai"] == AnalyzerAvailability.SKIPPED.value

    def test_empty_and_whitespace_source_rejected(self, isolated_client):
        client = isolated_client(_SuccessAIProvider())
        assert client.post("/api/v1/review", json={"source_code": ""}).status_code == 422
        assert client.post("/api/v1/review", json={"source_code": "   \n  "}).status_code == 400

    def test_oversized_source_returns_413(self, isolated_client):
        client = isolated_client(_SuccessAIProvider())
        oversized = "x = 1\n" * (settings.max_source_bytes // 6 + 10)
        resp = client.post(
            "/api/v1/review",
            json={"source_code": oversized, "language": SupportedLanguage.PYTHON.value},
        )
        assert resp.status_code == 413

    def test_explicit_language_mismatch_returns_400(self, isolated_client):
        client = isolated_client(_SuccessAIProvider())
        python_code = (
            "from __future__ import annotations\n"
            "import os\n"
            "def compute(x: int) -> int:\n"
            "    return x * 2\n"
        )
        resp = client.post(
            "/api/v1/review",
            json={"source_code": python_code, "language": "cpp"},
        )
        assert resp.status_code == 400
        assert "python" in resp.json()["detail"].lower()
        assert "cpp" in resp.json()["detail"].lower()
