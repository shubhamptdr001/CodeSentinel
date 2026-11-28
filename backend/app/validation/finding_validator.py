"""Validates finding locations, evidence excerpts, counter-evidence, deduplication, and patches."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Optional

from app.rag.secret_redactor import redact_secrets
from app.schemas.finding import (
    Evidence,
    Finding,
    FindingSource,
    Severity,
    VerificationStatus,
)
from app.validation.patch_validator import validate_suggested_diff

_SEVERITY_RANK = {
    Severity.CRITICAL: 5,
    Severity.HIGH: 4,
    Severity.MEDIUM: 3,
    Severity.LOW: 2,
    Severity.INFO: 1,
}

_DOWNGRADE_MAP = {
    Severity.CRITICAL: Severity.HIGH,
    Severity.HIGH: Severity.MEDIUM,
    Severity.MEDIUM: Severity.LOW,
    Severity.LOW: Severity.INFO,
    Severity.INFO: Severity.INFO,
}


@dataclass
class ValidationSummary:
    verified_findings: list[Finding] = field(default_factory=list)
    rejected_findings: list[tuple[Finding, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _safe_resolve_repo_file(root_resolved: Path, rel_path: str) -> Optional[Path]:
    if not rel_path or rel_path.startswith(("/", "\\")) or ":" in rel_path.split("/")[0]:
        return None
    norm = rel_path.replace("\\", "/")
    parts = PurePosixPath(norm).parts
    if any(part in ("..", "") for part in parts):
        return None
    candidate = (root_resolved / norm).resolve()
    if not candidate.is_relative_to(root_resolved) or not candidate.is_file():
        return None
    return candidate


def _read_lines_cached(
    root_resolved: Path,
    rel_path: str,
    cache: dict[str, Optional[list[str]]],
) -> Optional[list[str]]:
    if rel_path in cache:
        return cache[rel_path]
    target = _safe_resolve_repo_file(root_resolved, rel_path)
    if target is None:
        cache[rel_path] = None
        return None
    try:
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        cache[rel_path] = None
        return None
    cache[rel_path] = lines
    return lines


def _norm_ws(text: str) -> str:
    return " ".join(text.split())


def _excerpt_matches(lines: list[str], start_line: int, end_line: int, excerpt: str) -> bool:
    if start_line < 1 or end_line < start_line or end_line > len(lines):
        return False
    # Allow a +-1 line tolerance around the cited span for minor off-by-one line endings
    lo = max(0, start_line - 2)
    hi = min(len(lines), end_line + 1)
    window_raw = "\n".join(lines[lo:hi])
    window_redacted = redact_secrets(window_raw)

    norm_excerpt = _norm_ws(excerpt)
    if not norm_excerpt:
        return False
    return norm_excerpt in _norm_ws(window_raw) or norm_excerpt in _norm_ws(window_redacted)


def _overlap(a: Finding, b: Finding) -> bool:
    if a.file_path != b.file_path or a.category != b.category:
        return False
    return a.start_line <= b.end_line + 1 and b.start_line <= a.end_line + 1


def _deduplicate_findings(findings: list[Finding]) -> list[Finding]:
    deduped: list[Finding] = []
    for candidate in sorted(
        findings,
        key=lambda f: (-_SEVERITY_RANK[f.severity], -f.confidence, f.file_path, f.start_line),
    ):
        merged = False
        for existing in deduped:
            if _overlap(existing, candidate):
                existing_ev_ids = {ev.evidence_id for ev in existing.evidence}
                for ev in candidate.evidence:
                    if ev.evidence_id not in existing_ev_ids:
                        existing.evidence.append(ev)
                        existing_ev_ids.add(ev.evidence_id)
                for rf in candidate.related_files:
                    if rf not in existing.related_files:
                        existing.related_files.append(rf)
                if existing.source != candidate.source:
                    existing.source = FindingSource.HYBRID
                existing.confidence = max(existing.confidence, candidate.confidence)
                if not existing.suggested_diff and candidate.suggested_diff:
                    existing.suggested_diff = candidate.suggested_diff
                    existing.patch_status = candidate.patch_status
                merged = True
                break
        if not merged:
            deduped.append(candidate)
    return deduped


def validate_findings(
    workspace_root: Path,
    findings: list[Finding],
) -> ValidationSummary:
    """Verify file paths, line spans, evidence excerpts, counter-evidence, patches, and dedup."""
    root_resolved = workspace_root.resolve()
    line_cache: dict[str, Optional[list[str]]] = {}
    summary = ValidationSummary()
    valid_candidates: list[Finding] = []

    for finding in findings:
        lines = _read_lines_cached(root_resolved, finding.file_path, line_cache)
        if lines is None:
            rejected = finding.model_copy(
                update={"verification_status": VerificationStatus.REJECTED}
            )
            summary.rejected_findings.append(
                (rejected, f"File does not exist in pinned repo: {finding.file_path}")
            )
            continue

        if finding.start_line < 1 or finding.end_line < finding.start_line or finding.end_line > len(lines):
            rejected = finding.model_copy(
                update={"verification_status": VerificationStatus.REJECTED}
            )
            summary.rejected_findings.append(
                (
                    rejected,
                    f"Line span {finding.start_line}-{finding.end_line} out of range (1-{len(lines)})",
                )
            )
            continue

        if finding.confidence < 0.35:
            rejected = finding.model_copy(
                update={"verification_status": VerificationStatus.REJECTED}
            )
            summary.rejected_findings.append(
                (rejected, f"Confidence {finding.confidence:.2f} below threshold 0.35")
            )
            continue

        # Validate Evidence items
        verified_evidence: list[Evidence] = []
        for ev in finding.evidence:
            if not ev.evidence_id.strip():
                continue
            ev_lines = _read_lines_cached(root_resolved, ev.file_path, line_cache)
            if ev_lines is None:
                continue
            if _excerpt_matches(ev_lines, ev.start_line, ev.end_line, ev.excerpt):
                verified_evidence.append(ev)

        if not verified_evidence:
            rejected = finding.model_copy(
                update={"verification_status": VerificationStatus.REJECTED}
            )
            summary.rejected_findings.append(
                (rejected, "No valid source-matched evidence supplied")
            )
            continue

        # Check counter-evidence in root_cause
        severity = finding.severity
        status = VerificationStatus.VERIFIED
        lower_rc = finding.root_cause.lower()
        if "counter-evidence:" in lower_rc:
            ce_part = lower_rc.split("counter-evidence:", 1)[1]
            if any(marker in ce_part for marker in ("false positive", "not exploitable", "dead code")):
                rejected = finding.model_copy(
                    update={"verification_status": VerificationStatus.REJECTED}
                )
                summary.rejected_findings.append(
                    (rejected, "Counter-evidence indicates false positive")
                )
                continue
            if any(marker in ce_part for marker in ("mitigated", "validated upstream", "guarded by")):
                severity = _DOWNGRADE_MAP[severity]
                status = VerificationStatus.UNVERIFIED

        # Validate suggested diff on disposable copy only
        patch_res = validate_suggested_diff(
            root_resolved,
            finding.suggested_diff,
            default_file_path=finding.file_path,
        )
        suggested_diff = finding.suggested_diff if patch_res.status == "valid" else None

        # Validate related_files exist in pinned repo
        valid_related = [
            rf
            for rf in finding.related_files
            if _read_lines_cached(root_resolved, rf, line_cache) is not None
        ]

        validated = finding.model_copy(
            update={
                "severity": severity,
                "verification_status": status,
                "evidence": verified_evidence,
                "related_files": valid_related,
                "suggested_diff": suggested_diff,
                "patch_status": patch_res.status,
            }
        )
        valid_candidates.append(validated)

    summary.verified_findings = _deduplicate_findings(valid_candidates)
    return summary
