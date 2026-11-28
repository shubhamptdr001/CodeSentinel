"""Unit tests for JavaAnalyzer (PMD)."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

from app.analyzers.java_analyzer import JavaAnalyzer
from app.schemas.finding import Category, Severity, Source
from app.schemas.review import AnalyzerAvailability


class TestJavaAnalyzer:
    def test_writes_public_class_filename(self, tmp_path: Path):
        analyzer = JavaAnalyzer()
        written = analyzer._write_source("public class HelloWorld { }\n", tmp_path)
        assert written.name == "HelloWorld.java"

    def test_valid_clean_code_returns_no_findings(self):
        analyzer = JavaAnalyzer()
        ok_ver = MagicMock(stdout="PMD 7.0.0", stderr="", returncode=0)
        clean_json = json.dumps({"formatVersion": 0, "pmdVersion": "7.0.0", "files": []})
        clean_run = MagicMock(stdout=clean_json, stderr="", returncode=0)
        with patch("app.analyzers.base.subprocess.run", side_effect=[ok_ver, clean_run]):
            result = analyzer.analyze("public class Clean { }\n")
        assert result.availability == AnalyzerAvailability.OK
        assert result.findings == []

    def test_parses_pmd_violations(self):
        analyzer = JavaAnalyzer()
        ok_ver = MagicMock(stdout="PMD 7.0.0", stderr="", returncode=0)
        pmd_out = json.dumps({
            "formatVersion": 0,
            "pmdVersion": "7.0.0",
            "files": [
                {
                    "filename": "Demo.java",
                    "violations": [
                        {
                            "beginline": 2,
                            "endline": 2,
                            "description": "Avoid empty catch blocks",
                            "rule": "EmptyCatchBlock",
                            "ruleset": "Error Prone",
                            "priority": 2,
                        },
                        {
                            "beginline": 3,
                            "endline": 3,
                            "description": "Hardcoded cryptographic key",
                            "rule": "HardCodedCryptoKey",
                            "ruleset": "Security",
                            "priority": 1,
                        },
                    ],
                }
            ],
        })
        run_res = MagicMock(stdout=pmd_out, stderr="", returncode=4)
        source = "public class Demo {\n  void f() {}\n  String k = \"123\";\n}\n"
        with patch("app.analyzers.base.subprocess.run", side_effect=[ok_ver, run_res]):
            result = analyzer.analyze(source)

        assert result.availability == AnalyzerAvailability.OK
        assert len(result.findings) == 2
        assert result.findings[0].severity == Severity.HIGH
        assert result.findings[0].category == Category.BUG
        assert result.findings[0].line == 2
        assert result.findings[1].severity == Severity.CRITICAL
        assert result.findings[1].category == Category.SECURITY
        assert all(f.source == Source.STATIC_ANALYSIS for f in result.findings)

    def test_missing_tool_returns_unavailable(self):
        analyzer = JavaAnalyzer()
        with patch("app.analyzers.java_analyzer._resolve_pmd", return_value="nonexistent_pmd_xyz"):
            result = analyzer.analyze("public class A {}\n")
        assert result.availability == AnalyzerAvailability.UNAVAILABLE
        assert result.findings == []

    def test_malformed_json_returns_error(self):
        analyzer = JavaAnalyzer()
        ok_ver = MagicMock(stdout="PMD 7.0.0", stderr="", returncode=0)
        bad_json = MagicMock(stdout="{bad json", stderr="", returncode=1)
        with patch("app.analyzers.base.subprocess.run", side_effect=[ok_ver, bad_json]):
            result = analyzer.analyze("public class A {}\n")
        assert result.availability == AnalyzerAvailability.ERROR

    def test_timeout_returns_timeout_status(self):
        analyzer = JavaAnalyzer()
        ok_ver = MagicMock(stdout="PMD 7.0.0", stderr="", returncode=0)
        with patch(
            "app.analyzers.base.subprocess.run",
            side_effect=[ok_ver, subprocess.TimeoutExpired(cmd=[], timeout=30)],
        ):
            result = analyzer.analyze("public class A {}\n")
        assert result.availability == AnalyzerAvailability.TIMEOUT
        assert result.findings == []
