"""End-to-end autonomous repository review orchestrator."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Optional

from sqlalchemy.orm import Session, sessionmaker

from app.analysis.registry import AnalyzerRegistry
from app.core.config import settings
from app.core.interfaces import EmbeddingProvider, LLMProvider, RepositoryProvider
from app.core.logging import get_logger
from app.db.models import FindingORM, ReviewFileORM, ReviewORM
from app.graph.relationship_graph import build_code_graph
from app.investigation.llm_adapter import GeminiLLMAdapter
from app.investigation.models import InvestigationBudget
from app.investigation.planner import build_investigation_tasks
from app.investigation.runner import AutonomousInvestigator
from app.parsing.registry import ParserRegistry
from app.rag.chunker import CHUNKER_VERSION, CodeChunk, chunk_parsed_file
from app.rag.embeddings import DeterministicHashEmbeddingProvider, GeminiEmbeddingProvider
from app.rag.hybrid_retriever import HybridRetriever
from app.rag.lexical_store import SQLiteLexicalStore
from app.rag.secret_redactor import redact_secrets
from app.rag.vector_store import ChromaVectorStore
from app.repository.inventory import inventory_repository
from app.schemas.review import EventType, ReviewEvent, ReviewStage, ReviewStatus
from app.services.event_bus import ReviewEventBus
from app.services.github.github_provider import GitHubRepositoryProvider
from app.validation.finding_validator import validate_findings

logger = get_logger(__name__)


class ReviewCancelledError(Exception):
    """Raised internally when a review is cancelled mid-pipeline."""


class ReviewOrchestrator:
    """Runs the full public-GitHub-to-validated-findings pipeline."""

    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session],
        event_bus: ReviewEventBus,
        repo_provider: Optional[RepositoryProvider] = None,
        llm_provider: Optional[LLMProvider] = None,
        embedding_provider: Optional[EmbeddingProvider] = None,
        vector_store: Optional[ChromaVectorStore] = None,
        analyzer_registry: Optional[AnalyzerRegistry] = None,
    ) -> None:
        self._session_factory = session_factory
        self._event_bus = event_bus
        self._repo_provider = repo_provider or GitHubRepositoryProvider()
        self._llm_provider = llm_provider or GeminiLLMAdapter()
        self._embedding_provider = embedding_provider or (
            GeminiEmbeddingProvider()
            if settings.gemini_api_key.strip()
            else DeterministicHashEmbeddingProvider()
        )
        self._vector_store = vector_store
        self._analyzer_registry = analyzer_registry or AnalyzerRegistry()

    def _is_cancelled(self, review_id: str) -> bool:
        with self._session_factory() as db:
            row = db.get(ReviewORM, review_id)
            return bool(row and row.cancel_requested)

    def _update_review(self, review_id: str, **fields: Any) -> None:
        with self._session_factory() as db:
            row = db.get(ReviewORM, review_id)
            if row is None:
                return
            for k, v in fields.items():
                setattr(row, k, v)
            row.updated_at = datetime.now(timezone.utc)
            db.commit()

    def _emit_stage(
        self,
        review_id: str,
        stage: ReviewStage,
        message: str,
        progress: int,
    ) -> None:
        if self._is_cancelled(review_id):
            raise ReviewCancelledError("Review cancelled by user.")
        self._update_review(
            review_id,
            status=ReviewStatus.RUNNING.value,
            current_stage=stage.value,
            progress=progress,
        )
        self._event_bus.publish(
            review_id,
            ReviewEvent(
                review_id=review_id,
                event_type=EventType.STAGE,
                data={
                    "stage": stage.value,
                    "message": message,
                    "progress": progress,
                },
            ),
        )

    def _emit_warning(self, review_id: str, code: str, message: str) -> None:
        self._event_bus.publish(
            review_id,
            ReviewEvent(
                review_id=review_id,
                event_type=EventType.WARNING,
                data={"code": code, "message": message},
            ),
        )

    async def run_review(self, review_id: str, repository_url: str) -> None:
        snapshot_path: Optional[Path] = None
        lexical_store = SQLiteLexicalStore(":memory:")
        warnings: list[str] = []

        try:
            # 1. Validate URL
            self._emit_stage(
                review_id,
                ReviewStage.VALIDATING_URL,
                "Validating public GitHub repository URL",
                5,
            )
            owner, repo = self._repo_provider.validate_url(repository_url)

            # 2. Resolve immutable commit SHA
            self._emit_stage(
                review_id,
                ReviewStage.RESOLVING_METADATA,
                f"Resolving commit metadata for {owner}/{repo}",
                12,
            )
            meta = await self._repo_provider.resolve_metadata(owner, repo)
            self._update_review(
                review_id,
                owner=meta.owner,
                repo=meta.repo,
                default_branch=meta.default_branch,
                commit_sha=meta.commit_sha,
            )
            self._event_bus.publish(
                review_id,
                ReviewEvent(
                    review_id=review_id,
                    event_type=EventType.METADATA,
                    data={
                        "owner": meta.owner,
                        "repo": meta.repo,
                        "default_branch": meta.default_branch,
                        "commit_sha": meta.commit_sha,
                    },
                ),
            )

            # 3. Acquire pinned snapshot
            self._emit_stage(
                review_id,
                ReviewStage.ACQUIRING_SNAPSHOT,
                f"Checking out pinned commit {meta.commit_sha[:10]}",
                22,
            )
            snapshot_path = await self._repo_provider.acquire_snapshot(
                meta.owner, meta.repo, meta.commit_sha
            )

            # 4. Inventory repository & persist redacted file contents for viewer
            self._emit_stage(
                review_id,
                ReviewStage.INVENTORYING,
                "Inventorying repository files and coverage tiers",
                32,
            )
            inventory = inventory_repository(snapshot_path)
            self._persist_files(review_id, snapshot_path, inventory.files)

            # 5. Parse & build cross-file graph
            self._emit_stage(
                review_id,
                ReviewStage.PARSING_GRAPH,
                f"Parsing {len(inventory.files)} files and building symbol graph",
                45,
            )
            parser_registry = ParserRegistry()
            parsed_files = parser_registry.parse_workspace(snapshot_path, inventory.files)
            code_graph = build_code_graph(parsed_files, inventory=inventory)

            # 6. Index RAG chunks
            self._emit_stage(
                review_id,
                ReviewStage.INDEXING_RAG,
                "Chunking and indexing hybrid RAG store",
                58,
            )
            all_chunks: list[CodeChunk] = []
            chunks_by_file: dict[str, list[CodeChunk]] = {}
            for pf in parsed_files:
                target = snapshot_path / pf.file_path
                try:
                    source_text = target.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                f_chunks = chunk_parsed_file(
                    pf,
                    source_text,
                    review_id=review_id,
                    commit_sha=meta.commit_sha,
                )
                chunks_by_file[pf.file_path] = f_chunks
                all_chunks.extend(f_chunks)

            vector_store = self._vector_store or ChromaVectorStore(
                ephemeral=True,
                collection_name=f"cs_{review_id.replace('-', '')[:16]}",
            )
            embed_model_name = getattr(
                self._embedding_provider, "model_name", settings.embedding_model
            )
            if all_chunks:
                embeddings = self._embedding_provider.embed_texts(
                    [c.text for c in all_chunks]
                )
                vector_store.upsert_chunks(
                    review_id,
                    ids=[c.chunk_id for c in all_chunks],
                    texts=[c.text for c in all_chunks],
                    embeddings=embeddings,
                    metadatas=[
                        {
                            "file_path": c.file_path,
                            "start_line": c.start_line,
                            "end_line": c.end_line,
                            "symbol": c.symbol or "",
                            "chunk_kind": c.chunk_kind,
                            "commit_sha": c.commit_sha,
                            "embedding_model": embed_model_name,
                            "chunker_version": CHUNKER_VERSION,
                        }
                        for c in all_chunks
                    ],
                )
                lexical_store.index_chunks(all_chunks)

            retriever = HybridRetriever(
                embedding_provider=self._embedding_provider,
                vector_store=vector_store,
                lexical_store=lexical_store,
                code_graph=code_graph,
                chunks_by_file=chunks_by_file,
            )

            # 7. Static analysis
            self._emit_stage(
                review_id,
                ReviewStage.ANALYZING,
                "Running static analyzers on pinned snapshot",
                70,
            )
            analyzer_summary = self._analyzer_registry.run_all(
                snapshot_path, inventory.files
            )
            for w in analyzer_summary.warnings:
                warnings.append(w)
                self._emit_warning(review_id, "ANALYZER_WARNING", w)

            # Compute & emit coverage
            lang_counts: dict[str, int] = {}
            for fr in inventory.files:
                lang = fr.language or "unknown"
                lang_counts[lang] = lang_counts.get(lang, 0) + 1

            limitations: list[str] = []
            if not self._llm_provider.is_configured():
                limitations.append(
                    "Gemini API key not configured; AI investigation skipped."
                )
            if any(
                s.reason in {"max_file_count", "max_total_source_bytes"}
                for s in inventory.skipped
            ):
                limitations.append("Repository inventory hit configured file/size cap.")

            coverage_payload = {
                "indexed_files": len(inventory.files),
                "skipped_files": len(inventory.skipped),
                "skipped_reasons": [
                    {"path": s.relative_path, "reason": s.reason}
                    for s in inventory.skipped[:50]
                ],
                "languages": lang_counts,
                "analyzers_run": analyzer_summary.adapters_run,
                "analyzers_skipped": analyzer_summary.adapters_skipped,
                "limitations": limitations,
            }
            self._update_review(review_id, coverage_json=json.dumps(coverage_payload))
            self._event_bus.publish(
                review_id,
                ReviewEvent(
                    review_id=review_id,
                    event_type=EventType.COVERAGE,
                    data=coverage_payload,
                ),
            )

            # 8. Autonomous AI investigation
            self._emit_stage(
                review_id,
                ReviewStage.INVESTIGATING,
                "Investigating high-risk files and cross-file contracts",
                82,
            )
            max_tasks = settings.max_investigations
            tasks = build_investigation_tasks(
                inventory.files,
                parsed_files,
                code_graph,
                analyzer_summary.findings,
                max_tasks=max_tasks,
            )
            investigator = AutonomousInvestigator(
                llm_provider=self._llm_provider,
                retriever=retriever,
                budget=InvestigationBudget(
                    max_tasks=max_tasks,
                    max_llm_calls=max_tasks * max(1, settings.max_llm_calls_per_finding),
                    max_expansions_per_task=settings.max_retrieval_expansions,
                ),
            )
            inv_result = investigator.investigate(review_id, tasks)
            for w in inv_result.warnings:
                warnings.append(w)
                self._emit_warning(review_id, "INVESTIGATION_WARNING", w)

            # 9. Validate findings & patches
            self._emit_stage(
                review_id,
                ReviewStage.VALIDATING_FINDINGS,
                "Validating evidence spans and suggested patches",
                92,
            )
            raw_candidates = analyzer_summary.findings + inv_result.findings
            validation_summary = validate_findings(snapshot_path, raw_candidates)
            for w in validation_summary.warnings:
                warnings.append(w)
                self._emit_warning(review_id, "VALIDATION_WARNING", w)

            # 10. Persist findings
            self._emit_stage(
                review_id,
                ReviewStage.PERSISTING,
                f"Persisting {len(validation_summary.verified_findings)} verified findings",
                96,
            )
            self._persist_findings(review_id, validation_summary.verified_findings)
            for vf in validation_summary.verified_findings:
                self._event_bus.publish(
                    review_id,
                    ReviewEvent(
                        review_id=review_id,
                        event_type=EventType.FINDING,
                        data=vf.model_dump(mode="json"),
                    ),
                )

            final_status = (
                ReviewStatus.PARTIAL.value
                if limitations or warnings
                else ReviewStatus.COMPLETED.value
            )
            self._update_review(
                review_id,
                status=final_status,
                current_stage=ReviewStage.CLEANUP.value,
                progress=100,
                warnings_json=json.dumps(warnings),
                completed_at=datetime.now(timezone.utc),
            )
            self._event_bus.publish(
                review_id,
                ReviewEvent(
                    review_id=review_id,
                    event_type=EventType.COMPLETED,
                    data={
                        "status": final_status,
                        "finding_count": len(validation_summary.verified_findings),
                    },
                ),
            )

        except ReviewCancelledError:
            self._update_review(
                review_id,
                status=ReviewStatus.CANCELLED.value,
                completed_at=datetime.now(timezone.utc),
            )
            self._event_bus.publish(
                review_id,
                ReviewEvent(
                    review_id=review_id,
                    event_type=EventType.CANCELLED,
                    data={"status": ReviewStatus.CANCELLED.value},
                ),
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("Review pipeline failed", review_id=review_id, error=str(exc))
            self._update_review(
                review_id,
                status=ReviewStatus.FAILED.value,
                error_code="REVIEW_PIPELINE_ERROR",
                error_message=str(exc),
                completed_at=datetime.now(timezone.utc),
            )
            self._event_bus.publish(
                review_id,
                ReviewEvent(
                    review_id=review_id,
                    event_type=EventType.FAILED,
                    data={"error": {"code": "REVIEW_PIPELINE_ERROR", "message": str(exc)}},
                ),
            )
        finally:
            lexical_store.close()
            if snapshot_path is not None:
                try:
                    self._repo_provider.cleanup_snapshot(snapshot_path)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Failed to cleanup snapshot", error=str(exc))

    def _persist_files(
        self,
        review_id: str,
        snapshot_path: Path,
        files: list[Any],
    ) -> None:
        with self._session_factory() as db:
            for fr in files:
                content = ""
                line_count = fr.line_count
                target = snapshot_path / fr.relative_path
                try:
                    raw = target.read_text(encoding="utf-8", errors="replace")
                    content = redact_secrets(raw)
                    line_count = len(raw.splitlines())
                except OSError:
                    content = ""
                db.add(
                    ReviewFileORM(
                        review_id=review_id,
                        relative_path=fr.relative_path,
                        language=fr.language or "unknown",
                        coverage_tier=fr.coverage_tier.value,
                        size_bytes=fr.size_bytes,
                        line_count=line_count,
                        content=content,
                    )
                )
            db.commit()

    def _persist_findings(self, review_id: str, findings: list[Any]) -> None:
        with self._session_factory() as db:
            for f in findings:
                db.add(
                    FindingORM(
                        finding_id=f.finding_id,
                        review_id=review_id,
                        severity=f.severity.value,
                        category=f.category.value,
                        file_path=f.file_path,
                        start_line=f.start_line,
                        payload_json=f.model_dump_json(),
                    )
                )
            db.commit()
