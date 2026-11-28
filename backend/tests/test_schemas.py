"""Unit tests for Pydantic schemas (finding.py, review.py)."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas.finding import (
    Category,
    Finding,
    Severity,
    SeverityStatistics,
    Source,
)
from app.schemas.review import (
    AnalyzerStatus,
    DetectionStatus,
    ReviewRequest,
    ReviewResponse,
    ReviewStatus,
    SupportedLanguage,
)


# ---------------------------------------------------------------------------
# Finding schema
# ---------------------------------------------------------------------------

class TestFindingSchema:
    def _valid(self, **overrides) -> dict:
        base = dict(
            title="Test finding",
            severity=Severity.HIGH,
            category=Category.BUG,
            line=10,
            source=Source.STATIC_ANALYSIS,
            description="Something is wrong.",
            suggestion="Fix it.",
        )
        return {**base, **overrides}

    def test_valid_finding_constructs(self):
        f = Finding(**self._valid())
        assert f.title == "Test finding"
        assert f.severity == Severity.HIGH
        assert f.line == 10

    def test_line_none_is_allowed(self):
        f = Finding(**self._valid(line=None))
        assert f.line is None

    def test_line_zero_is_rejected(self):
        with pytest.raises(ValidationError):
            Finding(**self._valid(line=0))

    def test_line_negative_is_rejected(self):
        with pytest.raises(ValidationError):
            Finding(**self._valid(line=-5))

    def test_blank_title_is_rejected(self):
        with pytest.raises(ValidationError):
            Finding(**self._valid(title="   "))

    def test_empty_title_is_rejected(self):
        with pytest.raises(ValidationError):
            Finding(**self._valid(title=""))

    def test_invalid_severity_rejected(self):
        with pytest.raises(ValidationError):
            Finding(**self._valid(severity="CATASTROPHIC"))

    def test_invalid_category_rejected(self):
        with pytest.raises(ValidationError):
            Finding(**self._valid(category="STYLE"))

    def test_invalid_source_rejected(self):
        with pytest.raises(ValidationError):
            Finding(**self._valid(source="HUMAN"))

    def test_suggested_code_optional(self):
        f = Finding(**self._valid(suggested_code="x = 1"))
        assert f.suggested_code == "x = 1"
        f2 = Finding(**self._valid())
        assert f2.suggested_code is None

    def test_all_severity_values_accepted(self):
        for s in Severity:
            f = Finding(**self._valid(severity=s))
            assert f.severity == s

    def test_all_category_values_accepted(self):
        for c in Category:
            f = Finding(**self._valid(category=c))
            assert f.category == c


class TestSeverityStatistics:
    def _make_finding(self, severity: Severity) -> Finding:
        return Finding(
            title="x",
            severity=severity,
            category=Category.BUG,
            source=Source.STATIC_ANALYSIS,
            description="d",
            suggestion="s",
        )

    def test_empty_findings(self):
        stats = SeverityStatistics.from_findings([])
        assert stats.total == 0
        assert stats.critical == stats.high == stats.medium == stats.low == stats.info == 0

    def test_counts_per_severity(self):
        findings = [
            self._make_finding(Severity.CRITICAL),
            self._make_finding(Severity.HIGH),
            self._make_finding(Severity.HIGH),
            self._make_finding(Severity.MEDIUM),
            self._make_finding(Severity.LOW),
            self._make_finding(Severity.INFO),
        ]
        stats = SeverityStatistics.from_findings(findings)
        assert stats.total == 6
        assert stats.critical == 1
        assert stats.high == 2
        assert stats.medium == 1
        assert stats.low == 1
        assert stats.info == 1


# ---------------------------------------------------------------------------
# ReviewRequest schema
# ---------------------------------------------------------------------------

class TestReviewRequest:
    def test_minimal_request(self):
        r = ReviewRequest(source_code="print('hello')")
        assert r.language is None
        assert r.filename is None

    def test_explicit_language(self):
        r = ReviewRequest(source_code="x=1", language=SupportedLanguage.PYTHON)
        assert r.language == SupportedLanguage.PYTHON

    def test_empty_source_rejected(self):
        with pytest.raises(ValidationError):
            ReviewRequest(source_code="")

    def test_all_supported_languages_accepted(self):
        for lang in SupportedLanguage:
            r = ReviewRequest(source_code="x", language=lang)
            assert r.language == lang

    def test_unsupported_language_rejected(self):
        with pytest.raises(ValidationError):
            ReviewRequest(source_code="x", language="rust")

    def test_filename_accepted(self):
        r = ReviewRequest(source_code="x", filename="main.py")
        assert r.filename == "main.py"
