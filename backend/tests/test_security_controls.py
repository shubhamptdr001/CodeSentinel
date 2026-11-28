"""Automated security regression checks across backend and frontend."""
from __future__ import annotations

import ast
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_APP = REPO_ROOT / "backend" / "app"
FRONTEND_SRC = REPO_ROOT / "frontend" / "src"


def test_no_shell_true_or_eval_exec_in_backend_app():
    """Verify via AST that backend/app never uses shell=True, eval(), or exec()."""
    for py_file in BACKEND_APP.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in {"eval", "exec"}:
                    raise AssertionError(f"Disallowed {node.func.id}() call in {py_file}")
                for kw in node.keywords:
                    if (
                        kw.arg == "shell"
                        and isinstance(kw.value, ast.Constant)
                        and kw.value.value is True
                    ):
                        raise AssertionError(f"Disallowed shell=True in {py_file}")


def test_no_gemini_secrets_in_frontend():
    for ts_file in list(FRONTEND_SRC.rglob("*.ts")) + list(FRONTEND_SRC.rglob("*.tsx")):
        content = ts_file.read_text(encoding="utf-8")
        assert "GEMINI_API_KEY" not in content, f"Secret key name found in {ts_file}"
        assert "VITE_GEMINI" not in content, f"Vite Gemini env var found in {ts_file}"


def test_cors_does_not_allow_wildcard_origin():
    client = TestClient(app)
    resp = client.options(
        "/api/health",
        headers={"Origin": "https://evil.example.com", "Access-Control-Request-Method": "GET"},
    )
    assert resp.headers.get("access-control-allow-origin") != "*"
