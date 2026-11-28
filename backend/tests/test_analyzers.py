"""Unit tests for the analyzer base class and registry.

We test the base class by providing a minimal concrete implementation
(a TestAnalyzer) that does not depend on any external tool.
"""
from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch


from app.analyzers.base import BaseAnalyzer
from app.analyzers import registry
from app.schemas.finding import Category, Finding, Severity, Source
from app.schemas.review import AnalyzerAvailability, SupportedLanguage


# ---------------------------------------------------------------------------
# Minimal concrete analyzer for testing
# ---------------------------------------------------------------------------

class _EchoAnalyzer(BaseAnalyzer):
    """A test analyzer that always reports one finding and uses 'echo' as tool."""

    language = SupportedLanguage.PYTHON
    tool_name = "echo"

    def _version_command(self) -> list[str]:
        return ["echo", "1.0"]

    def _write_source(self, source_code: str, tmp_dir: Path) -> Path:
        p = tmp_dir / "source.py"
        p.write_text(source_code, encoding="utf-8")
        return p

    def _build_command(self, source_path: Path) -> list[str]:
        return ["echo", str(source_path)]

    def _parse_output(self, stdout, stderr, return_code, source_code) -> list[Finding]:
        return [
            Finding(
                title="Echo finding",
                severity=Severity.LOW,
                category=Category.QUALITY,
                line=1,
                source=Source.STATIC_ANALYSIS,
                description="Tool ran successfully.",
                suggestion="No action needed.",
            )
        ]


class _UnavailableAnalyzer(BaseAnalyzer):
    """An analyzer whose tool is always missing."""

    language = SupportedLanguage.CPP
    tool_name = "nonexistent_tool_xyz"

    def _version_command(self) -> list[str]:
        return ["nonexistent_tool_xyz", "--version"]

    def _write_source(self, source_code: str, tmp_dir: Path) -> Path:
        p = tmp_dir / "source.cpp"
        p.write_text(source_code, encoding="utf-8")
        return p

    def _build_command(self, source_path: Path) -> list[str]:
        return ["nonexistent_tool_xyz", str(source_path)]

    def _parse_output(self, stdout, stderr, return_code, source_code) -> list[Finding]:
        return []


# ---------------------------------------------------------------------------
# BaseAnalyzer tests
# ---------------------------------------------------------------------------

class TestBaseAnalyzerValidation:
    def test_empty_source_returns_error(self):
        analyzer = _EchoAnalyzer()
        result = analyzer.analyze("")
        assert result.availability == AnalyzerAvailability.ERROR
        assert "empty" in (result.error_message or "").lower()

    def test_whitespace_only_source_returns_error(self):
        analyzer = _EchoAnalyzer()
        result = analyzer.analyze("   \n\t  ")
        assert result.availability == AnalyzerAvailability.ERROR

    def test_oversized_source_returns_error(self, tmp_path):
        from app.core.config import settings
        analyzer = _EchoAnalyzer()
        big_source = "x = 1\n" * (settings.max_source_bytes // 6 + 1)
        result = analyzer.analyze(big_source)
        assert result.availability == AnalyzerAvailability.ERROR
        assert "size" in (result.error_message or "").lower()


class TestBaseAnalyzerAvailability:
    def test_available_tool_returns_available(self):
        # 'echo' is available on all platforms (Windows: built-in, Unix: /bin/echo)
        analyzer = _EchoAnalyzer()
        avail = analyzer.check_availability()
        assert avail.available is True

    def test_unavailable_tool_returns_not_available(self):
        analyzer = _UnavailableAnalyzer()
        avail = analyzer.check_availability()
        assert avail.available is False
        assert avail.error is not None

    def test_unavailable_tool_analyze_returns_unavailable_status(self):
        analyzer = _UnavailableAnalyzer()
        result = analyzer.analyze("int main() { return 0; }")
        assert result.availability == AnalyzerAvailability.UNAVAILABLE
        assert result.findings == []


class TestBaseAnalyzerTimeout:
    def test_timeout_returns_timeout_status(self):
        """Simulate a subprocess timeout."""
        analyzer = _EchoAnalyzer()
        with patch("app.analyzers.base.subprocess.run") as mock_run:
            # check_availability succeeds
            mock_avail = MagicMock()
            mock_avail.stdout = "1.0"
            mock_avail.stderr = ""
            # First call (version check) succeeds, second call (actual run) times out
            mock_run.side_effect = [mock_avail, subprocess.TimeoutExpired(cmd=[], timeout=30)]
            result = analyzer.analyze("x = 1")
        assert result.availability == AnalyzerAvailability.TIMEOUT
        assert result.findings == []


class TestBaseAnalyzerLineClamping:
    def test_valid_line_accepted(self):
        analyzer = _EchoAnalyzer()
        source = "line1\nline2\nline3"
        assert analyzer._clamp_line(2, source) == 2

    def test_zero_line_clamped_to_none(self):
        analyzer = _EchoAnalyzer()
        assert analyzer._clamp_line(0, "x = 1") is None

    def test_beyond_last_line_clamped_to_none(self):
        analyzer = _EchoAnalyzer()
        source = "line1\nline2"  # 2 lines
        assert analyzer._clamp_line(5, source) is None

    def test_exactly_last_line_accepted(self):
        analyzer = _EchoAnalyzer()
        source = "a\nb\nc"  # 3 lines
        assert analyzer._clamp_line(3, source) == 3

    def test_none_line_passthrough(self):
        analyzer = _EchoAnalyzer()
        assert analyzer._clamp_line(None, "x") is None


# ---------------------------------------------------------------------------
# Registry tests
# ---------------------------------------------------------------------------

class TestAnalyzerRegistry:
    def setup_method(self):
        """Isolate registry state between tests by saving/restoring it."""
        from app.analyzers import registry as reg
        self._orig = dict(reg._registry)

    def teardown_method(self):
        from app.analyzers import registry as reg
        reg._registry.clear()
        reg._registry.update(self._orig)

    def test_register_and_get(self):
        analyzer = _EchoAnalyzer()
        registry.register(analyzer)
        retrieved = registry.get(SupportedLanguage.PYTHON)
        assert retrieved is analyzer

    def test_get_unregistered_returns_none(self):
        result = registry.get(SupportedLanguage.JAVA)
        # Only valid if JAVA isn't registered in this isolated test
        # We ensure it isn't by checking the restored state doesn't include it
        # (clean registry from teardown/setup)
        if SupportedLanguage.JAVA not in self._orig:
            assert result is None

    def test_is_registered(self):
        analyzer = _EchoAnalyzer()
        registry.register(analyzer)
        assert registry.is_registered(SupportedLanguage.PYTHON)

    def test_available_languages_includes_registered(self):
        analyzer = _EchoAnalyzer()
        registry.register(analyzer)
        langs = registry.available_languages()
        assert SupportedLanguage.PYTHON in langs

    def test_register_overwrites_previous(self):
        a1 = _EchoAnalyzer()
        a2 = _EchoAnalyzer()
        registry.register(a1)
        registry.register(a2)
        assert registry.get(SupportedLanguage.PYTHON) is a2


    def test_language_mismatch_returns_error(self):
        from app.analyzers.cpp_analyzer import CppAnalyzer

        analyzer = CppAnalyzer()
        python_code = (
            "from __future__ import annotations\n"
            "import os\n"
            "def main() -> None:\n"
            "    print(os.getcwd())\n"
        )
        result = analyzer.analyze(python_code)
        assert result.availability == AnalyzerAvailability.ERROR
        assert "python" in (result.error_message or "").lower()
