"""Python static analyzer backed by Ruff."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Optional

from app.analyzers.base import BaseAnalyzer
from app.schemas.finding import Category, Finding, Severity, Source
from app.schemas.review import SupportedLanguage


def _resolve_ruff() -> str:
    """Locate the ruff executable, preferring the current Python venv."""
    venv_bin = Path(sys.executable).parent
    for candidate_name in ("ruff.exe", "ruff"):
        candidate = venv_bin / candidate_name
        if candidate.is_file():
            return str(candidate)
    return shutil.which("ruff") or "ruff"


def _map_ruff_rule(code: Optional[str]) -> tuple[Severity, Category]:
    """Map a Ruff rule code (e.g. 'F821', 'S105') to (Severity, Category)."""
    if not code:
        return Severity.CRITICAL, Category.BUG

    upper = code.upper()
    if upper.startswith("S"):
        return Severity.HIGH, Category.SECURITY
    if upper.startswith("E9") or upper == "SYNTAX-ERROR":
        return Severity.CRITICAL, Category.BUG
    if upper in {"F821", "F822", "F823", "F811", "F631", "F632"}:
        return Severity.HIGH, Category.BUG
    if upper.startswith("B"):
        return Severity.MEDIUM, Category.BUG
    if upper.startswith("PERF"):
        return Severity.MEDIUM, Category.PERFORMANCE
    if upper.startswith("F"):
        return Severity.MEDIUM, Category.QUALITY
    if upper.startswith(("E", "W", "I")):
        return Severity.LOW, Category.QUALITY
    return Severity.LOW, Category.MAINTAINABILITY


class PythonAnalyzer(BaseAnalyzer):
    """Static analyzer for Python using Ruff."""

    language = SupportedLanguage.PYTHON
    tool_name = "ruff"

    def _version_command(self) -> list[str]:
        return [_resolve_ruff(), "--version"]

    def _write_source(self, source_code: str, tmp_dir: Path) -> Path:
        path = tmp_dir / "snippet.py"
        path.write_text(source_code, encoding="utf-8")
        return path

    def _build_command(self, source_path: Path) -> list[str]:
        return [
            _resolve_ruff(),
            "check",
            "--output-format",
            "json",
            "--no-cache",
            "--select",
            "E,W,F,B,S,PERF",
            str(source_path),
        ]

    def _parse_output(
        self,
        stdout: str,
        stderr: str,
        return_code: int,
        source_code: str,
    ) -> list[Finding]:
        text = stdout.strip()
        if not text:
            if return_code not in (0, 1) and stderr.strip():
                raise ValueError(f"Ruff failed: {stderr.strip()[:300]}")
            return []

        try:
            items = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON from Ruff: {exc}") from exc

        if not isinstance(items, list):
            raise ValueError("Expected JSON list from Ruff.")

        findings: list[Finding] = []
        for item in items:
            if not isinstance(item, dict):
                raise ValueError("Expected dict items in Ruff JSON output.")

            code = item.get("code")
            message = str(item.get("message") or "Ruff diagnostic").strip()
            location = item.get("location") or {}
            row = location.get("row") if isinstance(location, dict) else None
            line = self._clamp_line(int(row) if isinstance(row, int) else None, source_code)

            severity, category = _map_ruff_rule(code)
            rule_label = f"[{code}] " if code else ""

            fix = item.get("fix")
            fix_msg = (
                fix.get("message")
                if isinstance(fix, dict) and fix.get("message")
                else None
            )
            suggestion = (
                str(fix_msg)
                if fix_msg
                else f"Resolve Ruff rule {code or 'diagnostic'}: {message}"
            )

            findings.append(
                Finding(
                    title=f"{rule_label}{message}"[:200],
                    severity=severity,
                    category=category,
                    line=line,
                    source=Source.STATIC_ANALYSIS,
                    description=f"Ruff reported {code or 'syntax/lint issue'}: {message}",
                    suggestion=suggestion,
                )
            )

        return findings
