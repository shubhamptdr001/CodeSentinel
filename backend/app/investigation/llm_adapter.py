"""Single structured Gemini LLM adapter with retries, timeout, and schema validation."""
from __future__ import annotations

from typing import Any, Optional, TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel, ValidationError
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

TModel = TypeVar("TModel", bound=BaseModel)
_FALLBACK_LLM_MODELS = ("gemini-2.5-flash", "gemini-2.0-flash")


def _gemini_compatible_schema(schema_cls: type[Any]) -> Any:
    """Return a JSON schema dict with `default` keys stripped for Gemini API compatibility."""
    if not (isinstance(schema_cls, type) and issubclass(schema_cls, BaseModel)):
        return schema_cls

    def _strip(node: Any) -> Any:
        if isinstance(node, dict):
            return {k: _strip(v) for k, v in node.items() if k != "default"}
        if isinstance(node, list):
            return [_strip(item) for item in node]
        return node

    return _strip(schema_cls.model_json_schema())


class LLMResponseError(RuntimeError):
    """Raised when the LLM returns empty, malformed, or schema-invalid output."""


class _TransientLLMError(RuntimeError):
    """Internal marker for transient Gemini API failures eligible for retry."""


class GeminiLLMAdapter:
    """Sole gateway for structured Gemini reasoning calls."""

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout_seconds: Optional[int] = None,
    ) -> None:
        self._api_key = (api_key if api_key is not None else settings.gemini_api_key).strip()
        self._model = model or settings.gemini_model
        self._timeout_seconds = timeout_seconds or settings.ai_timeout_seconds
        self._client: Optional[genai.Client] = None
        self.calls_made: int = 0
        self.estimated_tokens: int = 0

    def is_configured(self) -> bool:
        return bool(self._api_key)

    def _get_client(self) -> genai.Client:
        if not self._api_key:
            raise LLMResponseError("Gemini API key is not configured.")
        if self._client is None:
            self._client = genai.Client(
                api_key=self._api_key,
                http_options=types.HttpOptions(timeout=self._timeout_seconds * 1000),
            )
        return self._client

    def generate_structured(
        self,
        system_instruction: str,
        prompt: str,
        response_schema: type[TModel],
    ) -> TModel:
        raw_text = self._invoke_with_retry(system_instruction, prompt, response_schema)
        self.calls_made += 1
        self.estimated_tokens += max(1, (len(system_instruction) + len(prompt) + len(raw_text)) // 4)
        try:
            return response_schema.model_validate_json(raw_text)
        except (ValidationError, ValueError) as exc:
            raise LLMResponseError(
                f"Malformed structured response from model: {exc}"
            ) from exc

    @retry(
        retry=retry_if_exception_type(_TransientLLMError),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=4),
        reraise=True,
    )
    def _invoke_with_retry(
        self,
        system_instruction: str,
        prompt: str,
        response_schema: type[Any],
    ) -> str:
        client = self._get_client()
        candidate_models = list(dict.fromkeys([self._model, *_FALLBACK_LLM_MODELS]))
        gemini_schema = _gemini_compatible_schema(response_schema)
        last_exc: Optional[Exception] = None
        response: Any = None

        for model_name in candidate_models:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        temperature=0.1,
                        response_mime_type="application/json",
                        response_schema=gemini_schema,
                    ),
                )
                self._model = model_name
                break
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                msg = str(exc).lower()
                if "404" in msg or "not_found" in msg or "not found" in msg:
                    logger.warning(
                        "Gemini model unavailable; trying fallback",
                        model=model_name,
                        error=str(exc),
                    )
                    continue
                if any(k in msg for k in ("429", "503", "500", "timeout", "unavailable", "rate")):
                    raise _TransientLLMError(str(exc)) from exc
                raise LLMResponseError(f"Gemini request failed: {exc}") from exc
        else:
            raise LLMResponseError(f"Gemini request failed: {last_exc}") from last_exc

        text = getattr(response, "text", None) or ""
        if not text.strip():
            raise LLMResponseError("Empty response from Gemini model.")
        return text
