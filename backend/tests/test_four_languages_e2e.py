"""Four-language end-to-end API integration tests."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.ai.base import AIReviewResult, BaseAIProvider
from app.api.routes.reviews import get_review_service
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.review.orchestrator import ReviewOrchestrator
from app.schemas.finding import Category, Finding, Severity, Source
from app.schemas.review import ReviewStatus
from app.services.review_service import ReviewService


class _MockAI(BaseAIProvider):
    def is_configured(self) -> bool:
        return True

    def review(self, source_code, language, static_findings=None) -> AIReviewResult:
        return AIReviewResult(
            summary=f"Completed AI review for {language.value}.",
            findings=[
                Finding(
                    title=f"{language.value} maintainability note",
                    severity=Severity.INFO,
                    category=Category.MAINTAINABILITY,
                    line=1,
                    source=Source.AI_ANALYSIS,
                    description="Consider adding documentation.",
                    suggestion="Add a concise docstring or comment.",
                )
            ],
        )


@pytest.fixture()
def e2e_client(tmp_path: Path):
    db_file = tmp_path / "e2e.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)
    app = create_app()

    def _db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    service = ReviewService(orchestrator=ReviewOrchestrator(ai_provider=_MockAI()))
    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_review_service] = lambda: service

    yield TestClient(app)
    app.dependency_overrides.clear()
    engine.dispose()


def test_python_e2e_autodetect(e2e_client: TestClient):
    code = (
        "import os\n"
        "def compute(x: int) -> int:\n"
        "    return x * 2\n"
    )
    resp = e2e_client.post("/api/v1/review", json={"source_code": code})
    assert resp.status_code == 200
    body = resp.json()
    assert body["language"] == "python"
    assert body["status"] == ReviewStatus.COMPLETE.value
    assert body["statistics"]["total"] >= 2


def test_javascript_e2e_autodetect(e2e_client: TestClient):
    code = (
        "const greet = (name) => {\n"
        "    console.log(name);\n"
        "};\n"
        "export default greet;\n"
    )
    resp = e2e_client.post("/api/v1/review", json={"source_code": code})
    assert resp.status_code == 200
    body = resp.json()
    assert body["language"] == "javascript"
    assert body["status"] == ReviewStatus.COMPLETE.value


def test_cpp_e2e_with_mocked_clang_tidy(e2e_client: TestClient):
    code = "#include <iostream>\nint main() { std::cout << 1; return 0; }\n"
    ok_ver = MagicMock(stdout="LLVM 18.0", stderr="", returncode=0)
    ok_run = MagicMock(stdout="", stderr="", returncode=0)
    with patch("app.analyzers.base.subprocess.run", side_effect=[ok_ver, ok_run]):
        resp = e2e_client.post("/api/v1/review", json={"source_code": code})
    assert resp.status_code == 200
    body = resp.json()
    assert body["language"] == "cpp"
    assert body["status"] == ReviewStatus.COMPLETE.value


def test_java_e2e_with_mocked_pmd(e2e_client: TestClient):
    code = (
        "import java.util.List;\n"
        "public class App {\n"
        "    public static void main(String[] args) {\n"
        "        System.out.println(\"hi\");\n"
        "    }\n"
        "}\n"
    )
    ok_ver = MagicMock(stdout="PMD 7.0", stderr="", returncode=0)
    ok_run = MagicMock(stdout=json.dumps({"files": []}), stderr="", returncode=0)
    with patch("app.analyzers.base.subprocess.run", side_effect=[ok_ver, ok_run]):
        resp = e2e_client.post("/api/v1/review", json={"source_code": code})
    assert resp.status_code == 200
    body = resp.json()
    assert body["language"] == "java"
    assert body["status"] == ReviewStatus.COMPLETE.value
