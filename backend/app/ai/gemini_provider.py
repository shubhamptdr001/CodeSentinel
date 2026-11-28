"""Google Gemini AI review provider implementation."""
from __future__ import annotations

import concurrent.futures
import json
import logging
from typing import Optional

from google import genai
from google.genai import types
from pydantic import BaseModel, Field, ValidationError

from app.ai.base import (
    AIInvalidOutputError,
    AIProviderError,
    AIReviewResult,
    AITimeoutError,
    AIUnavailableError,
    BaseAIProvider,
)
from app.ai.prompts.review_prompt import SYSTEM_INSTRUCTION, build_review_prompt
from app.core.config import settings
from app.schemas.finding import Category, Finding, Severity, Source
from app.schemas.review import SupportedLanguage

logger = logging.getLogger(__name__)


class _AIFindingPayload(BaseModel):
    """Schema requested from Gemini for each individual finding."""

    title: str = Field(..., min_length=1, max_length=200)
    severity: Severity
    category: Category
    line: Optional[int] = None
    description: str = Field(..., min_length=1)
    suggestion: str = Field(..., min_length=1)
    suggested_code: Optional[str] = None


class _AIRawResponse(BaseModel):
    """Top-level structured JSON response expected from Gemini."""

    summary: str = Field(..., min_length=1)
    findings: list[_AIFindingPayload] = Field(default_factory=list)


class GeminiAIProvider(BaseAIProvider):
    """Code review provider backed by the Google Gemini API (google-genai SDK)."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout_seconds: Optional[int] = None,
    ) -> None:
        self._api_key = api_key if api_key is not None else settings.gemini_api_key
        self._model = model or settings.gemini_model
        self._timeout = timeout_seconds or settings.ai_timeout_seconds

    def is_configured(self) -> bool:
        return bool(self._api_key and self._api_key.strip())

    def review(
        self,
        source_code: str,
        language: SupportedLanguage,
        static_findings: list[Finding] | None = None,
    ) -> AIReviewResult:
        if not self.is_configured():
            raise AIUnavailableError("GEMINI_API_KEY is not configured.")

        prompt = build_review_prompt(source_code, language, static_findings)
        raw_text = self._invoke_model(prompt)
        return self._parse_response(raw_text)

    def _invoke_model(self, prompt: str) -> str:
        """Call Gemini with low-variance settings and enforce AI timeout."""
        client = genai.Client(
            api_key=self._api_key,
            http_options=types.HttpOptions(timeout=self._timeout * 1000),
        )
        config = types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            temperature=0.1,
            response_mime_type="application/json",
            response_schema=_AIRawResponse,
        )

        def _call() -> str:
            response = client.models.generate_content(
                model=self._model,
                contents=prompt,
                config=config,
            )
            return response.text or ""

        executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        future = executor.submit(_call)
        try:
            return future.result(timeout=self._timeout)
        except concurrent.futures.TimeoutError as exc:
            logger.warning("Gemini API call timed out after %ss", self._timeout)
            raise AITimeoutError(
                f"AI review timed out after {self._timeout}s."
            ) from exc
        except AIProviderError:
            raise
        except Exception as exc:  # noqa: BLE001
            # Never log or expose API keys in error messages
            err_name = type(exc).__name__
            status_code = getattr(exc, "code", None)
            logger.error("Gemini API error (%s, code=%s)", err_name, status_code)
            detail = f"{err_name} ({status_code})" if status_code else err_name
            raise AIProviderError(
                f"Gemini API request failed: {detail}"
            ) from exc
        finally:
            executor.shutdown(wait=False)

    def _parse_response(self, raw_text: str) -> AIReviewResult:
        """Parse and Pydantic-validate Gemini's JSON output."""
        text = raw_text.strip()
        if not text:
            raise AIInvalidOutputError("AI returned an empty response.")

        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise AIInvalidOutputError(f"AI returned invalid JSON: {exc}") from exc

        try:
            parsed = _AIRawResponse.model_validate(data)
        except ValidationError as exc:
            raise AIInvalidOutputError(
                f"AI response failed schema validation: {exc}"
            ) from exc

        findings: list[Finding] = []
        for item in parsed.findings:
            # Normalize invalid/non-positive line numbers before Finding validation
            line = item.line if (item.line is not None and item.line >= 1) else None
            findings.append(
                Finding(
                    title=item.title,
                    severity=item.severity,
                    category=item.category,
                    line=line,
                    source=Source.AI_ANALYSIS,
                    description=item.description,
                    suggestion=item.suggestion,
                    suggested_code=item.suggested_code,
                )
            )

        return AIReviewResult(summary=parsed.summary.strip(), findings=findings)
