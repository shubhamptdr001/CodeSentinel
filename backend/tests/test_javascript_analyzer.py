"""Unit and integration tests for JavaScriptAnalyzer (ESLint)."""
from __future__ import annotations

import json
import subprocess
from unittest.mock import MagicMock, patch

from app.analyzers.javascript_analyzer import JavaScriptAnalyzer
from app.schemas.finding import Category, Severity, Source
from app.schemas.review import AnalyzerAvailability


class TestJavaScriptAnalyzerReal:
    """Tests that invoke the local ESLint binary."""

    def test_availability(self):
        analyzer = JavaScriptAnalyzer()
        avail = analyzer.check_availability()
        assert avail.available is True
        assert avail.version is not None

    def test_valid_clean_code_returns_no_findings(self):
        analyzer = JavaScriptAnalyzer()
        code = "const x = 42;\nconsole.log(x);\n"
        result = analyzer.analyze(code)
        assert result.availability == AnalyzerAvailability.OK
        assert result.findings == []

    def test_detects_eval_and_undef(self):
        analyzer = JavaScriptAnalyzer()
        code = (
            "const userInput = '1 + 1';\n"
            "eval(userInput);\n"
            "console.log(missingVar);\n"
        )
        result = analyzer.analyze(code)
        assert result.availability == AnalyzerAvailability.OK
        assert len(result.findings) >= 2
        assert any(f.category == Category.SECURITY for f in result.findings)
        assert any(f.category == Category.BUG for f in result.findings)
        assert all(f.source == Source.STATIC_ANALYSIS for f in result.findings)

    def test_detects_syntax_error(self):
        analyzer = JavaScriptAnalyzer()
        code = "const x = (;\n"
        result = analyzer.analyze(code)
        assert result.availability == AnalyzerAvailability.OK
        assert len(result.findings) >= 1
        assert result.findings[0].severity == Severity.CRITICAL
        assert result.findings[0].category == Category.BUG


class TestJavaScriptAnalyzerFailureModes:
    def test_missing_tool_returns_unavailable(self):
        analyzer = JavaScriptAnalyzer()
        with patch("app.analyzers.javascript_analyzer._resolve_eslint", return_value="nonexistent_eslint_xyz"):
            result = analyzer.analyze("const x = 1;\n")
        assert result.availability == AnalyzerAvailability.UNAVAILABLE
        assert result.findings == []

    def test_malformed_json_returns_error(self):
        analyzer = JavaScriptAnalyzer()
        ok_ver = MagicMock(stdout="v9.39.5", stderr="", returncode=0)
        bad_json = MagicMock(stdout="[not valid json", stderr="", returncode=1)
        with patch("app.analyzers.base.subprocess.run", side_effect=[ok_ver, bad_json]):
            result = analyzer.analyze("const x = 1;\n")
        assert result.availability == AnalyzerAvailability.ERROR

    def test_timeout_returns_timeout_status(self):
        analyzer = JavaScriptAnalyzer()
        ok_ver = MagicMock(stdout="v9.39.5", stderr="", returncode=0)
        with patch(
            "app.analyzers.base.subprocess.run",
            side_effect=[ok_ver, subprocess.TimeoutExpired(cmd=[], timeout=30)],
        ):
            result = analyzer.analyze("const x = 1;\n")
        assert result.availability == AnalyzerAvailability.TIMEOUT
        assert result.findings == []

    def test_parses_mocked_eslint_output(self):
        analyzer = JavaScriptAnalyzer()
        ok_ver = MagicMock(stdout="v9.39.5", stderr="", returncode=0)
        eslint_out = json.dumps([
            {
                "filePath": "snippet.js",
                "messages": [
                    {
                        "ruleId": "no-var",
                        "severity": 1,
                        "message": "Unexpected var, use let or const instead.",
                        "line": 1,
                    }
                ],
            }
        ])
        run_res = MagicMock(stdout=eslint_out, stderr="", returncode=1)
        with patch("app.analyzers.base.subprocess.run", side_effect=[ok_ver, run_res]):
            result = analyzer.analyze("var a = 1;\n")
        assert result.availability == AnalyzerAvailability.OK
        assert len(result.findings) == 1
        assert result.findings[0].severity == Severity.LOW
        assert result.findings[0].line == 1
