"""Embedding provider implementations (Gemini + deterministic local fallback)."""
from __future__ import annotations

import hashlib
import math
import re
from typing import Optional

from google import genai

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

EMBEDDING_VERSION = "v1"
_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+")
_GEMINI_EMBED_BATCH_SIZE = 100
_FALLBACK_EMBED_MODELS = ("gemini-embedding-001", "text-embedding-004")


class DeterministicHashEmbeddingProvider:
    """Deterministic normalized feature-hash embeddings for offline tests & fallback."""

    def __init__(self, dim: int = 128) -> None:
        self._dim = dim

    @property
    def model_name(self) -> str:
        return f"deterministic-hash-{self._dim}-{EMBEDDING_VERSION}"

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self._dim
            tokens = _TOKEN_RE.findall(text.lower())
            for tok in tokens:
                digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
                idx = int.from_bytes(digest[:4], "little") % self._dim
                sign = 1.0 if (digest[4] & 1) == 0 else -1.0
                vec[idx] += sign
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])
        return vectors


class GeminiEmbeddingProvider:
    """EmbeddingProvider backed by Google Gemini embedding API."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
    ) -> None:
        self._api_key = api_key if api_key is not None else settings.gemini_api_key
        self._model = model or settings.embedding_model

    @property
    def model_name(self) -> str:
        return self._model

    def is_configured(self) -> bool:
        return bool(self._api_key and self._api_key.strip())

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if not self.is_configured():
            return DeterministicHashEmbeddingProvider().embed_texts(texts)

        client = genai.Client(api_key=self._api_key)
        candidate_models = list(dict.fromkeys([self._model, *_FALLBACK_EMBED_MODELS]))

        for model_name in candidate_models:
            try:
                vectors: list[list[float]] = []
                for i in range(0, len(texts), _GEMINI_EMBED_BATCH_SIZE):
                    batch = texts[i : i + _GEMINI_EMBED_BATCH_SIZE]
                    response = client.models.embed_content(
                        model=model_name,
                        contents=batch,  # type: ignore[arg-type]
                    )
                    embeddings = getattr(response, "embeddings", None) or []
                    vectors.extend(list(e.values) for e in embeddings)
                if len(vectors) == len(texts):
                    self._model = model_name
                    return vectors
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Gemini embedding failed for model; trying fallback",
                    model=model_name,
                    error=str(exc),
                )

        logger.warning(
            "All Gemini embedding models failed; falling back to deterministic hash embeddings"
        )
        return DeterministicHashEmbeddingProvider().embed_texts(texts)
