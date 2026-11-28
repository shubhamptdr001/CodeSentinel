"""Unit tests for the finding validation layer."""
from __future__ import annotations

from app.review.finding_validator import validate_findings, validate_line_reference
from app.schemas.finding import Category, Finding, Severity, Source


def _make_finding(line: int | None) -> Finding:
    return Finding(
        title="  Sample issue  ",
        severity=Severity.MEDIUM,
        category=Category.BUG,
        line=line,
        source=Source.AI_ANALYSIS,
        description="  Detailed evidence.  ",
        suggestion="  Fix it.  ",
    )


class TestValidateLineReference:
    def test_valid_lines_preserved(self):
        source = "line1\nline2\nline3"
        assert validate_line_reference(1, source) == 1
        assert validate_line_reference(3, source) == 3

    def test_out_of_range_lines_normalized_to_none(self):
        source = "line1\nline2"
        assert validate_line_reference(0, source) is None
        assert validate_line_reference(-3, source) is None
        assert validate_line_reference(10, source) is None

    def test_none_preserved(self):
        assert validate_line_reference(None, "line1") is None


class TestValidateFindings:
    def test_clamps_invalid_line_and_strips_text(self):
        source = "a = 1\nb = 2\n"
        findings = [_make_finding(line=999), _make_finding(line=2)]
        validated = validate_findings(findings, source)

        assert validated[0].line is None
        assert validated[0].title == "Sample issue"
        assert validated[0].description == "Detailed evidence."
        assert validated[0].suggestion == "Fix it."
        assert validated[1].line == 2
