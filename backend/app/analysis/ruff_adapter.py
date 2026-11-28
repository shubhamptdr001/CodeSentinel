"""Ruff static analyzer adapter for Python files."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import sys
from typing import Any, Optional

from app.analysis.runner import run_trusted_binary
from app.core.config import settings
from app.rag.secret_redactor import redact_secrets
from app.schemas.finding import (
    Category,
    Evidence,
    Finding,
    FindingSource,
    Severity,
    VerificationStatus,
)
from app.schemas.review import FileRecord


def _find_ruff_binary() -> Optional[str]:
    sibling = Path(sys.executable).resolve().parent / (
        "ruff.exe" if sys.platform == "win32" else "ruff"
    )
    if sibling.is_file():
        return str(sibling)
    return shutil.which("ruff")


def _map_ruff_code(code: str) -> tuple[Severity, Category]:
    upper = code.upper()
    if upper.startswith("S"):
        return Severity.HIGH, Category.SECURITY
    if upper.startswith("PERF"):
        return Severity.MEDIUM, Category.PERFORMANCE
    if upper.startswith(("B", "F", "E9")):
        return Severity.MEDIUM, Category.BUG
    return Severity.LOW, Category.QUALITY


class RuffAnalyzerAdapter:
    """Runs `ruff check --output-format json --isolated` on Python files."""

    name = "ruff"
    supported_languages: tuple[str, ...] = ("python",)

    def __init__(self, binary_path: Optional[str] = None) -> None:
        self._binary = binary_path if binary_path is not None else _find_ruff_binary()

    def is_available(self) -> bool:
        return bool(self._binary)

    def analyze_workspace(
        self,
        workspace_root: Path,
        files: list[FileRecord],
    ) -> list[Finding]:
        if not self._binary:
            return []

        py_paths = [
            f.relative_path
            for f in files
            if f.language == "python"
            and (workspace_root / f.relative_path).resolve().is_relative_to(
                workspace_root.resolve()
            )
        ]
        if not py_paths:
            return []

        cmd = [
            self._binary,
            "check",
            "--output-format",
            "json",
            "--no-cache",
            "--isolated",
            *py_paths[:200],
        ]
        res = run_trusted_binary(
            cmd,
            cwd=workspace_root,
            timeout_seconds=settings.analyzer_timeout_seconds,
            max_output_bytes=settings.max_analyzer_output_bytes,
        )
        if res.timed_out:
            raise TimeoutError(res.error or "ruff timed out")
        if res.error:
            raise RuntimeError(res.error)
        if not res.stdout.strip():
            return []

        try:
            diagnostics: list[dict[str, Any]] = json.loads(res.stdout)
        except json.JSONDecodeError:
            return []

        return self.normalize_diagnostics(workspace_root, diagnostics)

    @staticmethod
    def normalize_diagnostics(
        workspace_root: Path,
        diagnostics: list[dict[str, Any]],
    ) -> list[Finding]:
        findings: list[Finding] = []
        root_resolved = workspace_root.resolve()
        for diag in diagnostics:
            raw_filename = str(diag.get("filename", ""))
            if not raw_filename:
                continue
            try:
                rel = Path(raw_filename).resolve().relative_to(root_resolved).as_posix()
            except ValueError:
                rel = Path(raw_filename).as_posix()

            loc = diag.get("location") or {}
            end_loc = diag.get("end_location") or loc
            start_line = max(1, int(loc.get("row", 1)))
            end_line = max(start_line, int(end_loc.get("row", start_line)))
            code = str(diag.get("code") or "RUFF")
            message = str(diag.get("message") or "Static analysis diagnostic")
            severity, category = _map_ruff_code(code)

            excerpt = redact_secrets(
                _read_line_excerpt(workspace_root / rel, start_line, end_line)
                or message
            )
            fid = hashlib.sha256(
                f"ruff:{rel}:{start_line}:{code}:{message}".encode("utf-8")
            ).hexdigest()[:24]
            ev_id = f"ev-{fid[:16]}"
            findings.append(
                Finding(
                    finding_id=f"sa-{fid}",
                    title=f"[{code}] {message}"[:200],
                    severity=severity,
                    category=category,
                    confidence=0.85,
                    file_path=rel,
                    start_line=start_line,
                    end_line=end_line,
                    source=FindingSource.STATIC_ANALYSIS,
                    root_cause=f"Ruff rule {code}: {message}",
                    impact="Static analysis detected a defect or code quality violation.",
                    suggestion=f"Address Ruff {code} diagnostic at {rel}:{start_line}.",
                    evidence=[
                        Evidence(
                            evidence_id=ev_id,
                            file_path=rel,
                            start_line=start_line,
                            end_line=end_line,
                            excerpt=excerpt,
                            source=FindingSource.STATIC_ANALYSIS,
                        )
                    ],
                    verification_status=VerificationStatus.VERIFIED,
                )
            )
        return findings


def _read_line_excerpt(path: Path, start_line: int, end_line: int) -> str:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    s = max(0, start_line - 1)
    e = min(len(lines), end_line)
    return "\n".join(lines[s:e]).strip()
