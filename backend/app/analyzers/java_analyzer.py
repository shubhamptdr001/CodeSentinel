"""Java static analyzer backed by PMD."""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from app.analyzers.base import BaseAnalyzer
from app.schemas.finding import Category, Finding, Severity, Source
from app.schemas.review import SupportedLanguage

_PUBLIC_CLASS_RE = re.compile(r"\bpublic\s+(?:class|interface|enum)\s+([A-Za-z_]\w*)")


def _resolve_pmd() -> str:
    return shutil.which("pmd") or "pmd"


def _map_pmd_priority(priority: int) -> Severity:
    return {
        1: Severity.CRITICAL,
        2: Severity.HIGH,
        3: Severity.MEDIUM,
        4: Severity.LOW,
        5: Severity.INFO,
    }.get(priority, Severity.MEDIUM)


def _map_pmd_ruleset(ruleset: str) -> Category:
    lower = ruleset.lower()
    if "security" in lower:
        return Category.SECURITY
    if "performance" in lower:
        return Category.PERFORMANCE
    if "error prone" in lower or "multithreading" in lower:
        return Category.BUG
    if "design" in lower or "code style" in lower:
        return Category.MAINTAINABILITY
    return Category.QUALITY


class JavaAnalyzer(BaseAnalyzer):
    """Static analyzer for Java using PMD."""

    language = SupportedLanguage.JAVA
    tool_name = "pmd"

    def _version_command(self) -> list[str]:
        return [_resolve_pmd(), "--version"]

    def _write_source(self, source_code: str, tmp_dir: Path) -> Path:
        match = _PUBLIC_CLASS_RE.search(source_code)
        filename = f"{match.group(1)}.java" if match else "Snippet.java"
        path = tmp_dir / filename
        path.write_text(source_code, encoding="utf-8")
        return path

    def _build_command(self, source_path: Path) -> list[str]:
        return [
            _resolve_pmd(),
            "check",
            "-d",
            str(source_path),
            "-R",
            "rulesets/java/quickstart.xml",
            "-f",
            "json",
            "--no-cache",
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
            if return_code not in (0, 4) and stderr.strip():
                raise ValueError(f"PMD failed: {stderr.strip()[:300]}")
            return []

        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON from PMD: {exc}") from exc

        if not isinstance(payload, dict):
            raise ValueError("Expected JSON object from PMD.")

        findings: list[Finding] = []
        for file_entry in payload.get("files", []):
            if not isinstance(file_entry, dict):
                continue
            for violation in file_entry.get("violations", []):
                if not isinstance(violation, dict):
                    continue
                rule = str(violation.get("rule") or "PMDRule")
                ruleset = str(violation.get("ruleset") or "")
                description = str(violation.get("description") or "PMD violation").strip()
                priority = int(violation.get("priority") or 3)
                beginline = violation.get("beginline")
                line_num = self._clamp_line(
                    int(beginline) if isinstance(beginline, int) else None,
                    source_code,
                )

                findings.append(
                    Finding(
                        title=f"[{rule}] {description}"[:200],
                        severity=_map_pmd_priority(priority),
                        category=_map_pmd_ruleset(ruleset),
                        line=line_num,
                        source=Source.STATIC_ANALYSIS,
                        description=f"PMD ({ruleset or 'General'}) [{rule}]: {description}",
                        suggestion=f"Resolve PMD rule '{rule}': {description}",
                    )
                )

        return findings
