"""Language detection module.

Detection strategy (in priority order):
1. Explicit user selection  → DetectionStatus.EXPLICIT, confidence 1.0
2. Filename extension       → DetectionStatus.DETECTED, confidence 0.95
3. Syntax-based heuristics  → DetectionStatus.DETECTED if score >= threshold
4. Ambiguous                → DetectionStatus.AMBIGUOUS, confidence returned as-is

Design constraints:
- Never executes submitted code.
- Never imports or eval()s submitted code.
- Heuristics use only regex and string matching on the source text.
- If confidence is below AMBIGUITY_THRESHOLD, return AMBIGUOUS so the
  caller can ask the user for explicit selection instead of guessing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from app.schemas.review import DetectionStatus, SupportedLanguage

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Minimum confidence score to report DETECTED instead of AMBIGUOUS.
AMBIGUITY_THRESHOLD = 0.60
# Raw signal weight at which syntax confidence reaches 1.0.
_STRONG_SIGNAL_TARGET = 6.0
# Minimum lead over the second-highest scoring language.
_MIN_MARGIN = 0.15

# Map file extensions to language identifiers.
_EXTENSION_MAP: dict[str, SupportedLanguage] = {
    ".py": SupportedLanguage.PYTHON,
    ".pyw": SupportedLanguage.PYTHON,
    ".cpp": SupportedLanguage.CPP,
    ".cc": SupportedLanguage.CPP,
    ".cxx": SupportedLanguage.CPP,
    ".c++": SupportedLanguage.CPP,
    ".hpp": SupportedLanguage.CPP,
    ".hxx": SupportedLanguage.CPP,
    ".h": SupportedLanguage.CPP,
    ".java": SupportedLanguage.JAVA,
    ".js": SupportedLanguage.JAVASCRIPT,
    ".mjs": SupportedLanguage.JAVASCRIPT,
    ".cjs": SupportedLanguage.JAVASCRIPT,
    ".jsx": SupportedLanguage.JAVASCRIPT,
    ".ts": SupportedLanguage.JAVASCRIPT,   # treat TypeScript as JS for analysis
    ".tsx": SupportedLanguage.JAVASCRIPT,
}

# ---------------------------------------------------------------------------
# Syntax heuristic patterns per language
# Each entry: (compiled pattern, weight)
# Weights are summed and normalised to [0, 1].
# ---------------------------------------------------------------------------

_PYTHON_SIGNALS: list[tuple[re.Pattern, float]] = [
    (re.compile(r"^\s*def\s+\w+\s*\(", re.MULTILINE), 2.0),
    (re.compile(r"^\s*class\s+\w+.*:", re.MULTILINE), 2.0),
    (re.compile(r"^\s*import\s+\w+", re.MULTILINE), 1.5),
    (re.compile(r"^\s*from\s+\w[\w.]+\s+import\s+", re.MULTILINE), 1.5),
    (re.compile(r":\s*$", re.MULTILINE), 1.0),          # colon-terminated lines
    (re.compile(r"\bprint\s*\(", re.MULTILINE), 0.5),
    (re.compile(r'""".*?"""', re.DOTALL), 0.5),          # docstrings
    (re.compile(r"^\s*#.*$", re.MULTILINE), 0.5),        # Python comments
    (re.compile(r"\bself\b"), 1.0),
    (re.compile(r"\bNone\b|\bTrue\b|\bFalse\b"), 0.5),
    (re.compile(r"\bif\s+__name__\s*==\s*['\"]__main__['\"]"), 2.0),
    (re.compile(r"->"), 0.3),                            # type hints
]
_PYTHON_MAX = sum(w for _, w in _PYTHON_SIGNALS)

_CPP_SIGNALS: list[tuple[re.Pattern, float]] = [
    (re.compile(r"#include\s*[<\"]"), 2.5),
    (re.compile(r"\bstd::\w+"), 1.5),
    (re.compile(r"\bcout\b|\bcin\b|\bcerr\b"), 1.5),
    (re.compile(r"\bint\s+main\s*\("), 2.5),
    (re.compile(r"\bnamespace\s+\w+"), 1.5),
    (re.compile(r"\btemplate\s*<"), 1.5),
    (re.compile(r"//.*$", re.MULTILINE), 0.5),
    (re.compile(r"/\*.*?\*/", re.DOTALL), 0.5),
    (re.compile(r"\bnew\s+\w+|\bdelete\s+\w+"), 1.0),
    (re.compile(r"\bvoid\b|\bchar\b|\blong\b|\bdouble\b|\bfloat\b"), 0.5),
    (re.compile(r";$", re.MULTILINE), 1.0),
    (re.compile(r"\busing\s+namespace"), 1.5),
]
_CPP_MAX = sum(w for _, w in _CPP_SIGNALS)

_JAVA_SIGNALS: list[tuple[re.Pattern, float]] = [
    (re.compile(r"\bpublic\s+(class|interface|enum)\s+\w+"), 2.5),
    (re.compile(r"\bimport\s+java\.\w+"), 2.0),
    (re.compile(r"\bSystem\.out\.print"), 1.5),
    (re.compile(r"\bpublic\s+static\s+void\s+main"), 2.5),
    (re.compile(r"\bString\[\]\s+args"), 1.5),
    (re.compile(r"@Override|@NotNull|@Nullable|@SuppressWarnings"), 1.0),
    (re.compile(r"\bextends\b|\bimplements\b"), 1.0),
    (re.compile(r"\bprivate\b|\bprotected\b|\bpublic\b"), 0.5),
    (re.compile(r"\bthrows\s+\w+"), 1.0),
    (re.compile(r"\bnew\s+\w+\s*\("), 0.5),
    (re.compile(r";$", re.MULTILINE), 1.0),
]
_JAVA_MAX = sum(w for _, w in _JAVA_SIGNALS)

_JS_SIGNALS: list[tuple[re.Pattern, float]] = [
    (re.compile(r"\bconst\b|\blet\b|\bvar\b"), 1.5),
    (re.compile(r"\bfunction\s+\w+\s*\(|\b\w+\s*=\s*function\s*\("), 1.5),
    (re.compile(r"=>\s*{|=>\s*\w+"), 1.5),              # arrow functions
    (re.compile(r"\bconsole\.(log|error|warn)\s*\("), 1.5),
    (re.compile(r"\brequire\s*\(|\bmodule\.exports\b"), 1.5),
    (re.compile(r"\bimport\s+\{.*\}\s+from\s+['\"]"), 2.0),
    (re.compile(r"\bexport\s+(default|const|function|class)"), 2.0),
    (re.compile(r"//.*$", re.MULTILINE), 0.3),
    (re.compile(r"\bdocument\.\w+|\bwindow\.\w+"), 1.5),
    (re.compile(r"===|!=="), 1.0),
    (re.compile(r"\bPromise\b|\basync\s+function|\bawait\b"), 1.0),
    (re.compile(r"\bundefined\b|\bnull\b"), 0.5),
]
_JS_MAX = sum(w for _, w in _JS_SIGNALS)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

@dataclass
class DetectionResult:
    language: Optional[SupportedLanguage]
    status: DetectionStatus
    confidence: float


def detect_language(
    source_code: str,
    *,
    explicit_language: Optional[SupportedLanguage] = None,
    filename: Optional[str] = None,
) -> DetectionResult:
    """Detect the programming language of *source_code*.

    Parameters
    ----------
    source_code:
        The raw source text.
    explicit_language:
        Language chosen explicitly by the user. Takes absolute priority.
    filename:
        Original filename (used only for the extension hint).

    Returns
    -------
    DetectionResult with language, status, and confidence score.
    """
    # 1. Explicit user selection — highest priority, unambiguous
    if explicit_language is not None:
        return DetectionResult(
            language=explicit_language,
            status=DetectionStatus.EXPLICIT,
            confidence=1.0,
        )

    # 2. Filename extension hint
    if filename:
        ext = _extract_extension(filename)
        if ext in _EXTENSION_MAP:
            return DetectionResult(
                language=_EXTENSION_MAP[ext],
                status=DetectionStatus.DETECTED,
                confidence=0.95,
            )

    # 3. Syntax-based heuristics
    return _detect_by_syntax(source_code)


def _extract_extension(filename: str) -> str:
    """Return the lowercased extension including the leading dot."""
    dot = filename.rfind(".")
    return filename[dot:].lower() if dot != -1 else ""


def _score_language(
    source: str,
    signals: list[tuple[re.Pattern, float]],
) -> float:
    """Return normalised [0, 1] score for a language given its signal patterns."""
    raw = sum(w for pat, w in signals if pat.search(source))
    return min(raw / _STRONG_SIGNAL_TARGET, 1.0)


def _detect_by_syntax(source_code: str) -> DetectionResult:
    """Score each language using its heuristic patterns and pick the winner."""
    scores: dict[SupportedLanguage, float] = {
        SupportedLanguage.PYTHON: _score_language(source_code, _PYTHON_SIGNALS),
        SupportedLanguage.CPP: _score_language(source_code, _CPP_SIGNALS),
        SupportedLanguage.JAVA: _score_language(source_code, _JAVA_SIGNALS),
        SupportedLanguage.JAVASCRIPT: _score_language(source_code, _JS_SIGNALS),
    }

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best_lang, best_score = ranked[0]
    second_score = ranked[1][1]

    if best_score < AMBIGUITY_THRESHOLD or (best_score - second_score) < _MIN_MARGIN:
        return DetectionResult(
            language=None,
            status=DetectionStatus.AMBIGUOUS,
            confidence=best_score,
        )

    return DetectionResult(
        language=best_lang,
        status=DetectionStatus.DETECTED,
        confidence=best_score,
    )


def check_language_mismatch(
    source_code: str,
    selected_language: SupportedLanguage,
) -> Optional[SupportedLanguage]:
    """Return the detected language if *source_code* clearly belongs to a
    different language than *selected_language*, otherwise return None.
    """
    detected = _detect_by_syntax(source_code)
    if (
        detected.status == DetectionStatus.DETECTED
        and detected.language is not None
        and detected.language != selected_language
    ):
        return detected.language
    return None
