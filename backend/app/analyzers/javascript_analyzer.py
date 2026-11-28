"""JavaScript static analyzer backed by ESLint."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Optional

from app.analyzers.base import BaseAnalyzer
from app.schemas.finding import Category, Finding, Severity, Source
from app.schemas.review import SupportedLanguage

# Minimal self-contained ESLint v9 flat config written into the temp dir
# so ESLint runs deterministically without touching project configs.
_ESLINT_FLAT_CONFIG = """\
export default [
  {
    languageOptions: {
      ecmaVersion: "latest",
      sourceType: "module",
      globals: {
        console: "readonly",
        process: "readonly",
        Buffer: "readonly",
        window: "readonly",
        document: "readonly",
        fetch: "readonly",
        require: "readonly",
        module: "readonly",
        exports: "readonly",
        setTimeout: "readonly",
        setInterval: "readonly",
        clearTimeout: "readonly",
        clearInterval: "readonly",
        Promise: "readonly"
      }
    },
    rules: {
      "no-unused-vars": "warn",
      "no-undef": "error",
      "no-unreachable": "error",
      "no-constant-condition": "warn",
      "no-dupe-keys": "error",
      "no-duplicate-case": "error",
      "eqeqeq": "warn",
      "no-eval": "error",
      "no-implied-eval": "error",
      "no-new-func": "error",
      "no-var": "warn",
      "prefer-const": "warn"
    }
  }
];
"""

_SECURITY_RULES = {"no-eval", "no-implied-eval", "no-new-func"}
_BUG_RULES = {"no-undef", "no-unreachable", "no-constant-condition", "no-dupe-keys", "no-duplicate-case"}


def _resolve_eslint() -> str:
    found = shutil.which("eslint")
    if found:
        return found
    # Fallback to project-local frontend/node_modules/.bin/eslint
    repo_root = Path(__file__).resolve().parents[3]
    bin_name = "eslint.cmd" if os.name == "nt" else "eslint"
    local_bin = repo_root / "frontend" / "node_modules" / ".bin" / bin_name
    if local_bin.is_file():
        return str(local_bin)
    return "eslint"


def _map_eslint_rule(
    rule_id: Optional[str],
    eslint_severity: int,
    fatal: bool,
) -> tuple[Severity, Category]:
    if fatal:
        return Severity.CRITICAL, Category.BUG
    if rule_id in _SECURITY_RULES:
        return Severity.HIGH, Category.SECURITY
    if rule_id in _BUG_RULES:
        return Severity.HIGH if eslint_severity == 2 else Severity.MEDIUM, Category.BUG
    if eslint_severity == 2:
        return Severity.HIGH, Category.QUALITY
    return Severity.LOW, Category.QUALITY


class JavaScriptAnalyzer(BaseAnalyzer):
    """Static analyzer for JavaScript using ESLint."""

    language = SupportedLanguage.JAVASCRIPT
    tool_name = "eslint"

    def _version_command(self) -> list[str]:
        return [_resolve_eslint(), "--version"]

    def _write_source(self, source_code: str, tmp_dir: Path) -> Path:
        config_path = tmp_dir / "eslint.config.mjs"
        config_path.write_text(_ESLINT_FLAT_CONFIG, encoding="utf-8")
        source_path = tmp_dir / "snippet.js"
        source_path.write_text(source_code, encoding="utf-8")
        return source_path

    def _build_command(self, source_path: Path) -> list[str]:
        return [
            _resolve_eslint(),
            "--config",
            str(source_path.parent / "eslint.config.mjs"),
            "--format",
            "json",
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
                raise ValueError(f"ESLint failed: {stderr.strip()[:300]}")
            return []

        try:
            files = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON from ESLint: {exc}") from exc

        if not isinstance(files, list):
            raise ValueError("Expected JSON list from ESLint.")

        findings: list[Finding] = []
        for file_entry in files:
            if not isinstance(file_entry, dict):
                continue
            for msg in file_entry.get("messages", []):
                if not isinstance(msg, dict):
                    continue
                rule_id = msg.get("ruleId")
                eslint_sev = int(msg.get("severity") or 1)
                fatal = bool(msg.get("fatal", False))
                message = str(msg.get("message") or "ESLint diagnostic").strip()
                raw_line = msg.get("line")
                line_num = self._clamp_line(
                    int(raw_line) if isinstance(raw_line, int) else None,
                    source_code,
                )

                severity, category = _map_eslint_rule(rule_id, eslint_sev, fatal)
                rule_label = f"[{rule_id}] " if rule_id else "[syntax] "

                findings.append(
                    Finding(
                        title=f"{rule_label}{message}"[:200],
                        severity=severity,
                        category=category,
                        line=line_num,
                        source=Source.STATIC_ANALYSIS,
                        description=f"ESLint ({rule_id or 'parse-error'}): {message}",
                        suggestion=f"Resolve ESLint rule '{rule_id or 'syntax'}': {message}",
                    )
                )

        return findings
