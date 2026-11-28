"""Finding deduplication layer.

Combines overlapping static-analysis and AI-analysis findings on the same
(or adjacent) lines without losing evidence from either source.
"""
from __future__ import annotations

from difflib import SequenceMatcher

from app.schemas.finding import Finding, Severity, Source

_SEVERITY_RANK: dict[Severity, int] = {
    Severity.CRITICAL: 5,
    Severity.HIGH: 4,
    Severity.MEDIUM: 3,
    Severity.LOW: 2,
    Severity.INFO: 1,
}


def _text_similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, a.lower().strip(), b.lower().strip()).ratio()


def _are_duplicates(first: Finding, second: Finding) -> bool:
    """Return True if two findings refer to the same underlying issue."""
    # Different lines more than 1 line apart are not considered duplicates
    if first.line is not None and second.line is not None:
        if abs(first.line - second.line) > 1:
            return False
    elif first.line != second.line:
        # One has a specific line and the other is file-level
        return False

    title_sim = _text_similarity(first.title, second.title)
    if title_sim >= 0.65:
        return True

    if first.category == second.category:
        desc_sim = _text_similarity(first.description, second.description)
        if title_sim >= 0.40 or desc_sim >= 0.55:
            return True

    return False


def _merge_findings(primary: Finding, secondary: Finding) -> Finding:
    """Merge *secondary* into *primary*, preserving evidence and highest severity."""
    # Prefer STATIC_ANALYSIS as primary source if one of them is static
    if secondary.source == Source.STATIC_ANALYSIS and primary.source != Source.STATIC_ANALYSIS:
        primary, secondary = secondary, primary

    best_severity = (
        primary.severity
        if _SEVERITY_RANK[primary.severity] >= _SEVERITY_RANK[secondary.severity]
        else secondary.severity
    )

    merged_description = primary.description
    if secondary.description and secondary.description not in primary.description:
        source_tag = "AI analysis" if secondary.source == Source.AI_ANALYSIS else "Static analysis"
        merged_description = f"{primary.description}\n[{source_tag}]: {secondary.description}"

    merged_suggestion = primary.suggestion
    if secondary.suggestion and secondary.suggestion not in primary.suggestion:
        merged_suggestion = f"{primary.suggestion} ({secondary.suggestion})"

    merged_code = primary.suggested_code or secondary.suggested_code

    return primary.model_copy(
        update={
            "severity": best_severity,
            "description": merged_description,
            "suggestion": merged_suggestion,
            "suggested_code": merged_code,
        }
    )


def deduplicate_findings(findings: list[Finding]) -> list[Finding]:
    """Deduplicate *findings* while preserving evidence from merged entries."""
    result: list[Finding] = []
    for candidate in findings:
        merged = False
        for idx, existing in enumerate(result):
            if _are_duplicates(existing, candidate):
                result[idx] = _merge_findings(existing, candidate)
                merged = True
                break
        if not merged:
            result.append(candidate)

    # Sort by severity (highest first), then line number (None last)
    result.sort(
        key=lambda f: (
            -_SEVERITY_RANK[f.severity],
            f.line if f.line is not None else 10**9,
        )
    )
    return result
