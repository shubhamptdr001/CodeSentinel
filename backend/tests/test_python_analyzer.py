"""Unit and integration tests for PythonAnalyzer (Ruff)."""
from __future__ import annotations

import subprocess
from unittest.mock import MagicMock, patch

from app.analyzers.python_analyzer import PythonAnalyzer
from app.schemas.finding import Category, Severity, Source
from app.schemas.review import AnalyzerAvailability


class TestPythonAnalyzerReal:
    """Tests that invoke the real Ruff binary installed in backend/venv."""

    def test_availability(self):
        analyzer = PythonAnalyzer()
        avail = analyzer.check_availability()
        assert avail.available is True
        assert avail.version is not None
        assert "ruff" in avail.version.lower()

    def test_valid_clean_code_returns_no_findings(self):
        analyzer = PythonAnalyzer()
        code = (
            "def add(a: int, b: int) -> int:\n"
            "    return a + b\n"
        )
        result = analyzer.analyze(code)
        assert result.availability == AnalyzerAvailability.OK
        assert result.findings == []

    def test_detects_unused_import_and_undefined_name(self):
        analyzer = PythonAnalyzer()
        code = (
            "import os\n"
            "def greet():\n"
            "    return unknown_var\n"
        )
        result = analyzer.analyze(code)
        assert result.availability == AnalyzerAvailability.OK
        assert len(result.findings) >= 2
        assert all(f.source == Source.STATIC_ANALYSIS for f in result.findings)
        lines = {f.line for f in result.findings}
        assert 1 in lines
        assert 3 in lines

    def test_detects_syntax_error(self):
        analyzer = PythonAnalyzer()
        code = "def broken(:\n    pass\n"
        result = analyzer.analyze(code)
        assert result.availability == AnalyzerAvailability.OK
        assert len(result.findings) >= 1
        assert any(f.severity == Severity.CRITICAL and f.category == Category.BUG for f in result.findings)


class TestPythonAnalyzerFailureModes:
    def test_missing_tool_returns_unavailable(self):
        analyzer = PythonAnalyzer()
        with patch("app.analyzers.python_analyzer._resolve_ruff", return_value="nonexistent_ruff_xyz"):
            result = analyzer.analyze("x = 1\n")
        assert result.availability == AnalyzerAvailability.UNAVAILABLE
        assert result.findings == []

    def test_malformed_json_returns_error(self):
        analyzer = PythonAnalyzer()
        ok_version = MagicMock(stdout="ruff 0.8.4", stderr="", returncode=0)
        bad_json = MagicMock(stdout="{not valid json", stderr="", returncode=1)
        with patch("app.analyzers.base.subprocess.run", side_effect=[ok_version, bad_json]):
            result = analyzer.analyze("x = 1\n")
        assert result.availability == AnalyzerAvailability.ERROR
        assert "parse" in (result.error_message or "").lower()

    def test_timeout_returns_timeout_status(self):
        analyzer = PythonAnalyzer()
        ok_version = MagicMock(stdout="ruff 0.8.4", stderr="", returncode=0)
        with patch(
            "app.analyzers.base.subprocess.run",
            side_effect=[ok_version, subprocess.TimeoutExpired(cmd=[], timeout=30)],
        ):
            result = analyzer.analyze("x = 1\n")
        assert result.availability == AnalyzerAvailability.TIMEOUT
        assert result.findings == []
