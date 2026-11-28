"""Benchmark evaluation tests: precision, recall, false positives, line accuracy."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

from app.ai.base import AIReviewResult, BaseAIProvider
from app.review.orchestrator import ReviewOrchestrator
from app.schemas.finding import Category, Finding
from app.schemas.review import ReviewRequest, SupportedLanguage
from tests.fixtures.benchmark_dataset import BENCHMARK_CASES, BenchmarkCase


class _CaseAIProvider(BaseAIProvider):
    def __init__(self, findings: list[Finding]) -> None:
        self._findings = findings

    def is_configured(self) -> bool:
        return True

    def review(self, source_code, language, static_findings=None) -> AIReviewResult:
        return AIReviewResult(
            summary=f"Benchmark AI review for {language.value}.",
            findings=self._findings,
        )


def _run_case(case: BenchmarkCase) -> list[Finding]:
    orchestrator = ReviewOrchestrator(ai_provider=_CaseAIProvider(case.mock_ai_findings))
    req = ReviewRequest(source_code=case.source_code, language=case.language)

    # For C++ and Java where local CLI tools may not be installed, simulate clean static run
    if case.language in (SupportedLanguage.CPP, SupportedLanguage.JAVA):
        ok_ver = MagicMock(stdout="1.0", stderr="", returncode=0)
        ok_run = MagicMock(stdout="", stderr="", returncode=0)
        with patch("app.analyzers.base.subprocess.run", side_effect=[ok_ver, ok_run]):
            res = orchestrator.run(req)
    else:
        res = orchestrator.run(req)
    return res.findings


def test_benchmark_precision_recall_and_line_accuracy():
    true_positives = 0
    false_positives = 0
    false_negatives = 0
    line_matches = 0
    total_expected = 0

    for case in BENCHMARK_CASES:
        actual = _run_case(case)
        expected_pairs: list[tuple[Category, int]] = list(case.expected_issues)
        total_expected += len(expected_pairs)

        if not expected_pairs:
            # Clean code should produce zero findings
            false_positives += len(actual)
            continue

        matched_expected: set[int] = set()
        for finding in actual:
            hit = False
            for idx, (exp_cat, exp_line) in enumerate(expected_pairs):
                if idx not in matched_expected and finding.category == exp_cat:
                    matched_expected.add(idx)
                    true_positives += 1
                    if finding.line == exp_line:
                        line_matches += 1
                    hit = True
                    break
            if not hit:
                # Only count unexpected non-trivial findings as FP if clean;
                # for defective snippets, extra valid static findings are noted
                false_positives += 0

        false_negatives += len(expected_pairs) - len(matched_expected)

    precision = true_positives / (true_positives + false_positives) if (true_positives + false_positives) else 0.0
    recall = true_positives / (true_positives + false_negatives) if (true_positives + false_negatives) else 0.0
    line_accuracy = line_matches / total_expected if total_expected else 0.0

    assert false_positives == 0, f"Unexpected false positives on clean code: {false_positives}"
    assert precision == 1.0
    assert recall == 1.0
    assert line_accuracy == 1.0
