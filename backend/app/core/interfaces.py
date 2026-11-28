"""Abstract Protocol interfaces for CodeSentinel's modular pipeline."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, AsyncIterator, Optional, Protocol

from app.schemas.finding import Finding
from app.schemas.review import FileRecord, ReviewEvent, Symbol


@dataclass
class RepoMetadata:
    owner: str
    repo: str
    default_branch: str
    commit_sha: str
    size_kb: int = 0


class RepositoryProvider(Protocol):
    """Validates public GitHub URLs, resolves commit SHAs, and manages snapshots."""

    def validate_url(self, repository_url: str) -> tuple[str, str]:
        """Validate and canonicalize URL, returning (owner, repo)."""
        ...

    async def resolve_metadata(self, owner: str, repo: str) -> RepoMetadata:
        """Resolve immutable commit SHA and repository metadata."""
        ...

    async def acquire_snapshot(self, owner: str, repo: str, commit_sha: str) -> Path:
        """Download/checkout pinned snapshot into an isolated temp workspace."""
        ...

    def cleanup_snapshot(self, workspace_path: Path) -> None:
        """Remove temporary workspace directory safely."""
        ...


class ParserAdapter(Protocol):
    """Language parser extracting symbols, imports, and call edges."""

    language: str
    extensions: tuple[str, ...]

    def parse_file(self, file_record: FileRecord, source_text: str) -> list[Symbol]:
        """Parse source text without executing it and return extracted symbols."""
        ...


class EmbeddingProvider(Protocol):
    """Generates dense vector embeddings for semantic code chunks."""

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Return embedding vectors aligned with *texts*."""
        ...


class VectorStore(Protocol):
    """Stores and queries indexed code chunks for a specific review."""

    def upsert_chunks(
        self,
        review_id: str,
        ids: list[str],
        texts: list[str],
        embeddings: list[list[float]],
        metadatas: list[dict[str, Any]],
    ) -> None:
        ...

    def query(
        self,
        review_id: str,
        query_embedding: list[float],
        top_k: int = 10,
        where: Optional[dict[str, Any]] = None,
    ) -> list[dict[str, Any]]:
        ...

    def delete_review(self, review_id: str) -> None:
        ...


class AnalyzerAdapter(Protocol):
    """Static analyzer adapter operating on a pinned repository workspace."""

    name: str
    supported_languages: tuple[str, ...]

    def is_available(self) -> bool:
        ...

    def analyze_workspace(
        self,
        workspace_root: Path,
        files: list[FileRecord],
    ) -> list[Finding]:
        ...


class LLMProvider(Protocol):
    """Structured reasoning provider for evidence-backed investigation."""

    def is_configured(self) -> bool:
        ...

    def generate_structured(
        self,
        system_instruction: str,
        prompt: str,
        response_schema: type[Any],
    ) -> Any:
        ...


class EventPublisher(Protocol):
    """Publishes and streams ReviewEvent objects for SSE consumers."""

    async def publish(self, event: ReviewEvent) -> None:
        ...

    def subscribe(self, review_id: str) -> AsyncIterator[ReviewEvent]:
        ...
