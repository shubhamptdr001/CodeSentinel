"""Static analyzer registry isolating missing tools, timeouts, and per-adapter errors."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from app.analysis.js_ts_analyzer import JSTSStaticAnalyzer
from app.analysis.multilang_analyzer import MultiLangStaticAnalyzer
from app.analysis.python_ast_analyzer import PythonASTSecurityAnalyzer
from app.analysis.ruff_adapter import RuffAnalyzerAdapter
from app.core.interfaces import AnalyzerAdapter
from app.core.logging import get_logger
from app.schemas.finding import Finding
from app.schemas.review import FileRecord

logger = get_logger(__name__)


@dataclass
class AnalyzerRunSummary:
    findings: list[Finding] = field(default_factory=list)
    adapters_run: list[str] = field(default_factory=list)
    adapters_skipped: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class AnalyzerRegistry:
    """Coordinates available static analyzers with error and timeout isolation."""

    def __init__(self, adapters: Optional[list[AnalyzerAdapter]] = None) -> None:
        self._adapters: list[AnalyzerAdapter] = (
            adapters
            if adapters is not None
            else [
                PythonASTSecurityAnalyzer(),
                JSTSStaticAnalyzer(),
                MultiLangStaticAnalyzer(),
                RuffAnalyzerAdapter(),
            ]
        )

    def run_all(
        self,
        workspace_root: Path,
        files: list[FileRecord],
    ) -> AnalyzerRunSummary:
        summary = AnalyzerRunSummary()
        present_languages = {f.language for f in files if f.language}
        seen_keys: set[tuple[str, int, str]] = set()

        for adapter in self._adapters:
            if not adapter.is_available():
                summary.adapters_skipped.append(adapter.name)
                summary.warnings.append(
                    f"Analyzer '{adapter.name}' is not installed/available; skipped."
                )
                continue

            if not any(lang in present_languages for lang in adapter.supported_languages):
                summary.adapters_skipped.append(adapter.name)
                continue

            try:
                adapter_findings = adapter.analyze_workspace(workspace_root, files)
                summary.adapters_run.append(adapter.name)
                for finding in adapter_findings:
                    dedup_key = (
                        finding.file_path,
                        finding.start_line,
                        finding.category.value,
                    )
                    if dedup_key not in seen_keys:
                        seen_keys.add(dedup_key)
                        summary.findings.append(finding)
            except TimeoutError as exc:
                msg = f"Analyzer '{adapter.name}' timed out: {exc}"
                logger.warning(msg)
                summary.warnings.append(msg)
            except Exception as exc:  # noqa: BLE001
                msg = f"Analyzer '{adapter.name}' failed: {exc}"
                logger.warning(msg)
                summary.warnings.append(msg)

        return summary
