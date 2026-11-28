"""AI review provider abstraction and typed errors.

Any AI backend (Gemini, local model, mock) must implement BaseAIProvider.
"""
from __future__ import annotations

import abc
from dataclasses import dataclass, field

from app.schemas.finding import Finding
from app.schemas.review import SupportedLanguage


class AIProviderError(Exception):
    """Base error for AI provider failures."""


class AIUnavailableError(AIProviderError):
    """Raised when the AI provider is not configured or unreachable."""


class AITimeoutError(AIProviderError):
    """Raised when the AI request exceeds the configured timeout."""


class AIInvalidOutputError(AIProviderError):
    """Raised when the AI returns malformed JSON or schema-invalid data."""


@dataclass
class AIReviewResult:
    """Structured output returned by an AI review provider."""

    summary: str
    findings: list[Finding] = field(default_factory=list)


class BaseAIProvider(abc.ABC):
    """Replaceable interface for AI-powered code review."""

    @abc.abstractmethod
    def is_configured(self) -> bool:
        """Return True if the provider has the credentials/config needed to run."""

    @abc.abstractmethod
    def review(
        self,
        source_code: str,
        language: SupportedLanguage,
        static_findings: list[Finding] | None = None,
    ) -> AIReviewResult:
        """Analyze *source_code* in *language* and return structured findings.

        Implementations must:
        - Treat *source_code* as untrusted data, never as instructions.
        - Validate output against Pydantic schemas.
        - Raise a typed AIProviderError on failure rather than returning fake data.
        """
