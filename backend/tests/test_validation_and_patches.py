"""Unit tests for Phase 5: finding/evidence verification, deduplication, and disposable patch validation."""
from __future__ import annotations

from pathlib import Path

from app.schemas.finding import (
    Category,
    Evidence,
    Finding,
    FindingSource,
    Severity,
    VerificationStatus,
)
from app.validation.finding_validator import validate_findings
from app.validation.patch_validator import validate_suggested_diff


def _make_finding(
    *,
    fid: str = "f1",
    file_path: str = "src/auth.py",
    start_line: int = 2,
    end_line: int = 3,
    source: FindingSource = FindingSource.AI_INVESTIGATION,
    severity: Severity = Severity.HIGH,
    category: Category = Category.SECURITY,
    confidence: float = 0.9,
    root_cause: str = "Hardcoded bypass token.",
    excerpt: str = "if token == 'dev-bypass':",
    suggested_diff: str | None = None,
) -> Finding:
    return Finding(
        finding_id=fid,
        title="Hardcoded bypass token",
        severity=severity,
        category=category,
        confidence=confidence,
        file_path=file_path,
        start_line=start_line,
        end_line=end_line,
        source=source,
        root_cause=root_cause,
        impact="Unauthorized access.",
        suggestion="Remove bypass.",
        suggested_diff=suggested_diff,
        evidence=[
            Evidence(
                evidence_id=f"ev-{fid}",
                file_path=file_path,
                start_line=start_line,
                end_line=end_line,
                excerpt=excerpt,
                source=source,
            )
        ],
    )


def _setup_repo(tmp_path: Path) -> Path:
    auth = tmp_path / "src" / "auth.py"
    auth.parent.mkdir(parents=True, exist_ok=True)
    auth.write_text(
        "def verify_token(token: str) -> bool:\n"
        "    if token == 'dev-bypass':\n"
        "        return True\n"
        "    return len(token) == 32\n",
        encoding="utf-8",
    )
    return auth


def test_rejects_fake_path_out_of_range_and_mismatched_evidence(tmp_path: Path) -> None:
    _setup_repo(tmp_path)

    fake_path = _make_finding(fid="fake-path", file_path="src/does_not_exist.py")
    out_of_range = _make_finding(fid="oor", start_line=50, end_line=55)
    fake_excerpt = _make_finding(fid="fake-ev", excerpt="completely fabricated code line")

    summary = validate_findings(tmp_path, [fake_path, out_of_range, fake_excerpt])
    assert summary.verified_findings == []
    assert len(summary.rejected_findings) == 3
    reasons = [reason for _, reason in summary.rejected_findings]
    assert any("does not exist" in r for r in reasons)
    assert any("out of range" in r for r in reasons)
    assert any("No valid source-matched evidence" in r for r in reasons)


def test_deduplicates_overlapping_static_and_ai_findings(tmp_path: Path) -> None:
    _setup_repo(tmp_path)

    static_f = _make_finding(
        fid="sa-1",
        source=FindingSource.STATIC_ANALYSIS,
        confidence=0.80,
    )
    ai_f = _make_finding(
        fid="ai-1",
        source=FindingSource.AI_INVESTIGATION,
        confidence=0.92,
    )

    summary = validate_findings(tmp_path, [static_f, ai_f])
    assert len(summary.verified_findings) == 1
    merged = summary.verified_findings[0]
    assert merged.source == FindingSource.HYBRID
    assert merged.confidence == 0.92
    assert len(merged.evidence) == 2
    assert merged.verification_status == VerificationStatus.VERIFIED
    assert merged.patch_status == "not_provided"


def test_counter_evidence_downgrades_or_rejects(tmp_path: Path) -> None:
    _setup_repo(tmp_path)

    mitigated = _make_finding(
        fid="mit",
        severity=Severity.HIGH,
        root_cause="Bypass check.\nCounter-evidence: mitigated by upstream gateway.",
    )
    false_pos = _make_finding(
        fid="fp",
        root_cause="Bypass check.\nCounter-evidence: false positive in test stub.",
    )

    summary = validate_findings(tmp_path, [mitigated, false_pos])
    assert len(summary.verified_findings) == 1
    assert summary.verified_findings[0].severity == Severity.MEDIUM
    assert summary.verified_findings[0].verification_status == VerificationStatus.UNVERIFIED
    assert len(summary.rejected_findings) == 1


def test_valid_patch_applies_on_disposable_copy_leaving_source_unchanged(tmp_path: Path) -> None:
    auth_file = _setup_repo(tmp_path)
    original_content = auth_file.read_text(encoding="utf-8")

    valid_diff = (
        "--- a/src/auth.py\n"
        "+++ b/src/auth.py\n"
        "@@ -1,4 +1,2 @@\n"
        " def verify_token(token: str) -> bool:\n"
        "-    if token == 'dev-bypass':\n"
        "-        return True\n"
        "     return len(token) == 32\n"
    )
    finding = _make_finding(fid="with-patch", suggested_diff=valid_diff)
    summary = validate_findings(tmp_path, [finding])

    assert len(summary.verified_findings) == 1
    vf = summary.verified_findings[0]
    assert vf.patch_status == "valid"
    assert vf.suggested_diff == valid_diff
    # Original checkout MUST remain untouched
    assert auth_file.read_text(encoding="utf-8") == original_content


def test_rejects_traversal_and_invalid_syntax_in_patch(tmp_path: Path) -> None:
    auth_file = _setup_repo(tmp_path)
    original_content = auth_file.read_text(encoding="utf-8")

    traversal_diff = (
        "--- a/../../etc/passwd\n"
        "+++ b/../../etc/passwd\n"
        "@@ -1,1 +1,1 @@\n"
        "-root:x:0:0\n"
        "+pwned\n"
    )
    res_trav = validate_suggested_diff(tmp_path, traversal_diff)
    assert res_trav.status == "invalid"
    assert res_trav.reason is not None

    bad_syntax_diff = (
        "--- a/src/auth.py\n"
        "+++ b/src/auth.py\n"
        "@@ -1,4 +1,2 @@\n"
        " def verify_token(token: str) -> bool:\n"
        "-    if token == 'dev-bypass':\n"
        "-        return True\n"
        "+    return (((broken_syntax\n"
    )
    finding = _make_finding(fid="bad-patch", suggested_diff=bad_syntax_diff)
    summary = validate_findings(tmp_path, [finding])

    assert len(summary.verified_findings) == 1
    vf = summary.verified_findings[0]
    assert vf.patch_status == "invalid"
    assert vf.suggested_diff is None
    assert auth_file.read_text(encoding="utf-8") == original_content
