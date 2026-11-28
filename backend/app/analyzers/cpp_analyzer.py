"""C++ static analyzer backed by clang-tidy."""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from app.analyzers.base import BaseAnalyzer
from app.schemas.finding import Category, Finding, Severity, Source
from app.schemas.review import SupportedLanguage

# Matches: /path/to/snippet.cpp:12:5: warning: message [check-name]
_DIAG_RE = re.compile(
    r"^.+?:(\d+):(\d+):\s+(error|warning|note):\s+(.+?)(?:\s+\[([^\]]+)\])?$"
)


def _resolve_clang_tidy() -> str:
    return shutil.which("clang-tidy") or "clang-tidy"


def _map_clang_tidy(level: str, check_name: str) -> tuple[Severity, Category]:
    lower_check = check_name.lower()
    if level == "error":
        return Severity.HIGH, Category.BUG
    if any(k in lower_check for k in ("security", "cert-")):
        return Severity.HIGH, Category.SECURITY
    if "bugprone-" in lower_check or "clang-analyzer-" in lower_check:
        return Severity.MEDIUM, Category.BUG
    if "performance-" in lower_check:
        return Severity.MEDIUM, Category.PERFORMANCE
    if any(k in lower_check for k in ("readability-", "modernize-")):
        return Severity.LOW, Category.MAINTAINABILITY
    return Severity.MEDIUM, Category.QUALITY


class CppAnalyzer(BaseAnalyzer):
    """Static analyzer for C++ using clang-tidy."""

    language = SupportedLanguage.CPP
    tool_name = "clang-tidy"

    def _version_command(self) -> list[str]:
        return [_resolve_clang_tidy(), "--version"]

    def _write_source(self, source_code: str, tmp_dir: Path) -> Path:
        path = tmp_dir / "snippet.cpp"
        path.write_text(source_code, encoding="utf-8")
        return path

    def _build_command(self, source_path: Path) -> list[str]:
        return [
            _resolve_clang_tidy(),
            str(source_path),
            "--checks=bugprone-*,clang-analyzer-*,performance-*,readability-*,modernize-*,cert-*",
            "--",
            "-std=c++17",
        ]

    def _parse_output(
        self,
        stdout: str,
        stderr: str,
        return_code: int,
        source_code: str,
    ) -> list[Finding]:
        combined = "\n".join(part for part in (stdout, stderr) if part).strip()
        if not combined:
            return []

        findings: list[Finding] = []
        matched_any_diag = False

        for raw_line in combined.splitlines():
            line_str = raw_line.strip()
            if not line_str:
                continue
            match = _DIAG_RE.match(line_str)
            if not match:
                continue

            matched_any_diag = True
            row_str, _col_str, level, message, check_name = match.groups()
            if level == "note":
                continue

            check = check_name or "clang-diagnostic"
            severity, category = _map_clang_tidy(level, check)
            line_num = self._clamp_line(int(row_str), source_code)

            findings.append(
                Finding(
                    title=f"[{check}] {message}"[:200],
                    severity=severity,
                    category=category,
                    line=line_num,
                    source=Source.STATIC_ANALYSIS,
                    description=f"clang-tidy ({level}) [{check}]: {message}",
                    suggestion=f"Address clang-tidy diagnostic '{check}': {message}",
                )
            )

        # If tool exited with a hard failure and produced output with zero recognizable diagnostics
        if return_code not in (0, 1) and not matched_any_diag:
            raise ValueError(f"Unrecognized clang-tidy failure output: {combined[:300]}")

        return findings
