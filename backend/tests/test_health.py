"""Tests for GET /api/health and correlation ID middleware."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app)


def test_health_returns_200(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200


def test_health_body_fields(client: TestClient) -> None:
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["service"] == "CodeSentinel"
    assert body["version"] == "0.2.0"
    assert "T" in body["timestamp"]
    assert body["python_version"].startswith("3.")


def test_correlation_id_propagated(client: TestClient) -> None:
    resp = client.get("/api/health", headers={"X-Correlation-ID": "corr-123"})
    assert resp.headers.get("X-Correlation-ID") == "corr-123"
    resp_auto = client.get("/api/health")
    assert resp_auto.headers.get("X-Correlation-ID")
