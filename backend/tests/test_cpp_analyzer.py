"""Unit tests for CppAnalyzer (clang-tidy)."""
from __future__ import annotations

import subprocess
from unittest.mock import MagicMock, patch

from app.analyzers.cpp_analyzer import CppAnalyzer
from app.schemas.finding import Category, Severity, Source
from app.schemas.review import AnalyzerAvailability


class TestCppAnalyzer:
    def test_valid_clean_code_returns_no_findings(self):
        analyzer = CppAnalyzer()
        ok_ver = MagicMock(stdout="LLVM version 18.1.0", stderr="", returncode=0)
        clean_run = MagicMock(stdout="", stderr="", returncode=0)
        with patch("app.analyzers.base.subprocess.run", side_effect=[ok_ver, clean_run]):
            result = analyzer.analyze("int main() { return 0; }\n")
        assert result.availability == AnalyzerAvailability.OK
        assert result.findings == []

    def test_parses_warnings_and_errors_and_skips_notes(self):
        analyzer = CppAnalyzer()
        ok_ver = MagicMock(stdout="LLVM version 18.1.0", stderr="", returncode=0)
        diag_out = (
            "/tmp/snippet.cpp:2:5: warning: Potential memory leak [clang-analyzer-unix.Malloc]\n"
            "/tmp/snippet.cpp:2:5: note: Memory is allocated here\n"
            "/tmp/snippet.cpp:3:10: error: use of undeclared identifier 'foo' [clang-diagnostic-error]\n"
            "/tmp/snippet.cpp:4:5: warning: loop variable is copied [performance-for-range-copy]\n"
        )
        run_res = MagicMock(stdout=diag_out, stderr="", returncode=1)
        source = "int main() {\n  int* p = new int;\n  foo();\n  for (auto x : v) {}\n}\n"
        with patch("app.analyzers.base.subprocess.run", side_effect=[ok_ver, run_res]):
            result = analyzer.analyze(source)

        assert result.availability == AnalyzerAvailability.OK
        assert len(result.findings) == 3
        assert all(f.source == Source.STATIC_ANALYSIS for f in result.findings)
        assert result.findings[0].line == 2
        assert result.findings[0].category == Category.BUG
        assert result.findings[1].severity == Severity.HIGH
        assert result.findings[2].category == Category.PERFORMANCE

    def test_missing_tool_returns_unavailable(self):
        analyzer = CppAnalyzer()
        with patch("app.analyzers.cpp_analyzer._resolve_clang_tidy", return_value="nonexistent_clang_tidy_xyz"):
            result = analyzer.analyze("int main() { return 0; }\n")
        assert result.availability == AnalyzerAvailability.UNAVAILABLE
        assert result.findings == []

    def test_malformed_failure_output_returns_error(self):
        analyzer = CppAnalyzer()
        ok_ver = MagicMock(stdout="LLVM version 18.1.0", stderr="", returncode=0)
        bad_run = MagicMock(stdout="corrupted binary garbage", stderr="", returncode=2)
        with patch("app.analyzers.base.subprocess.run", side_effect=[ok_ver, bad_run]):
            result = analyzer.analyze("int main() { return 0; }\n")
        assert result.availability == AnalyzerAvailability.ERROR

    def test_timeout_returns_timeout_status(self):
        analyzer = CppAnalyzer()
        ok_ver = MagicMock(stdout="LLVM version 18.1.0", stderr="", returncode=0)
        with patch(
            "app.analyzers.base.subprocess.run",
            side_effect=[ok_ver, subprocess.TimeoutExpired(cmd=[], timeout=30)],
        ):
            result = analyzer.analyze("int main() { return 0; }\n")
        assert result.availability == AnalyzerAvailability.TIMEOUT
        assert result.findings == []
