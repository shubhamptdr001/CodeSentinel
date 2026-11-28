"""Unit tests for the finding deduplication layer."""
from __future__ import annotations

from app.review.deduplicator import deduplicate_findings
from app.schemas.finding import Category, Finding, Severity, Source


def _finding(
    *,
    title: str,
    severity: Severity = Severity.MEDIUM,
    category: Category = Category.BUG,
    line: int | None = 5,
    source: Source = Source.STATIC_ANALYSIS,
    description: str = "Evidence.",
    suggestion: str = "Fix.",
    suggested_code: str | None = None,
) -> Finding:
    return Finding(
        title=title,
        severity=severity,
        category=category,
        line=line,
        source=source,
        description=description,
        suggestion=suggestion,
        suggested_code=suggested_code,
    )


class TestDeduplicateFindings:
    def test_merges_overlapping_static_and_ai_findings_preserving_evidence(self):
        static_f = _finding(
            title="Use of eval detected",
            severity=Severity.HIGH,
            category=Category.SECURITY,
            line=3,
            source=Source.STATIC_ANALYSIS,
            description="ESLint [no-eval]: eval can be harmful.",
            suggestion="Avoid eval().",
        )
        ai_f = _finding(
            title="Use of eval() allows arbitrary code execution",
            severity=Severity.CRITICAL,
            category=Category.SECURITY,
            line=3,
            source=Source.AI_ANALYSIS,
            description="User-controlled input reaches eval() on line 3.",
            suggestion="Use JSON.parse() instead.",
            suggested_code="const data = JSON.parse(raw);",
        )

        deduped = deduplicate_findings([ai_f, static_f])
        assert len(deduped) == 1
        merged = deduped[0]
        assert merged.source == Source.STATIC_ANALYSIS
        assert merged.severity == Severity.CRITICAL
        assert "eval can be harmful" in merged.description
        assert "User-controlled input reaches eval()" in merged.description
        assert merged.suggested_code == "const data = JSON.parse(raw);"

    def test_preserves_distinct_findings_on_same_line(self):
        f1 = _finding(
            title="SQL injection via string concatenation",
            category=Category.SECURITY,
            line=10,
            description="Query built with f-string.",
        )
        f2 = _finding(
            title="Unused local variable 'tmp'",
            category=Category.QUALITY,
            line=10,
            description="Variable tmp is never read.",
        )

        deduped = deduplicate_findings([f1, f2])
        assert len(deduped) == 2

    def test_preserves_similar_findings_on_distant_lines(self):
        f1 = _finding(title="Unused variable", line=2)
        f2 = _finding(title="Unused variable", line=20)
        deduped = deduplicate_findings([f1, f2])
        assert len(deduped) == 2

    def test_sorts_by_severity_then_line(self):
        low = _finding(
            title="Low style issue",
            severity=Severity.LOW,
            category=Category.QUALITY,
            line=1,
            description="Formatting nit.",
        )
        crit = _finding(
            title="Critical security issue",
            severity=Severity.CRITICAL,
            category=Category.SECURITY,
            line=10,
            description="Command injection.",
        )
        high_early = _finding(
            title="High early bug",
            severity=Severity.HIGH,
            category=Category.BUG,
            line=2,
            description="Null dereference.",
        )
        high_late = _finding(
            title="High late perf",
            severity=Severity.HIGH,
            category=Category.PERFORMANCE,
            line=8,
            description="Quadratic loop.",
        )

        deduped = deduplicate_findings([low, high_late, crit, high_early])
        assert [f.title for f in deduped] == [
            "Critical security issue",
            "High early bug",
            "High late perf",
            "Low style issue",
        ]
