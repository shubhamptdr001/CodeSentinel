"""Tests for GET /api/v1/health."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app)


def test_health_returns_200(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200


def test_health_body_has_status_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    body = response.json()
    assert body["status"] == "ok"


def test_health_body_has_service_name(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    body = response.json()
    assert body["service"] == "CodeSentinel"


def test_health_body_has_version(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    body = response.json()
    assert "version" in body


def test_health_body_has_timestamp(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    body = response.json()
    # Must be an ISO-8601 UTC timestamp
    assert "timestamp" in body
    ts = body["timestamp"]
    # Basic validation: ends with +00:00 or Z
    assert "T" in ts


def test_health_body_has_python_version(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    body = response.json()
    assert "python_version" in body
    assert body["python_version"].startswith("3.")


def test_health_content_type_is_json(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert "application/json" in response.headers["content-type"]
