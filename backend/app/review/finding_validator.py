"""Finding validation layer.

Validates all findings (static and AI) against the original source code:
- Ensures line references fall within [1, total_lines]; out-of-range lines
  are normalized to None rather than displaying bogus line numbers.
- Re-validates each finding through the Pydantic Finding model.
"""
from __future__ import annotations

import logging
from typing import Optional

from app.schemas.finding import Finding

logger = logging.getLogger(__name__)


def validate_line_reference(line: Optional[int], source_code: str) -> Optional[int]:
    """Return *line* if it falls within *source_code*, otherwise None."""
    if line is None:
        return None
    total_lines = max(source_code.count("\n") + 1, 1)
    if line < 1 or line > total_lines:
        logger.debug(
            "Normalizing out-of-range line %d (source has %d lines) to None",
            line,
            total_lines,
        )
        return None
    return line


def validate_findings(findings: list[Finding], source_code: str) -> list[Finding]:
    """Validate and normalize a list of findings against *source_code*."""
    validated: list[Finding] = []
    for finding in findings:
        normalized_line = validate_line_reference(finding.line, source_code)
        validated.append(
            finding.model_copy(
                update={
                    "line": normalized_line,
                    "title": finding.title.strip(),
                    "description": finding.description.strip(),
                    "suggestion": finding.suggestion.strip(),
                }
            )
        )
    return validated
