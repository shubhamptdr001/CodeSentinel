# Development Log — CodeSentinel (Revised Architecture)

---

## Phase 0 — Foundation

**Date:** 2026-11-28
**Status:** Complete

### Scope
- Replaced the prior pasted-code review implementation with the public GitHub repository review foundation.
- Removed obsolete pasted-code modules (`detection/`, `analyzers/`, `ai/`, `review/`, `models/`, `services/`, `api/routes/reviews.py`, and pasted-code frontend components/types).
- Installed and pinned Phase 0 dependencies (`aiosqlite`, `chromadb`, `tree-sitter`, `tree-sitter-language-pack`, `tenacity`, `structlog`, `pytest-asyncio`, `mypy`).
- Added `Settings` (`backend/app/core/config.py`) and `backend/.env.example` with repository/file/investigation limits.
- Added structured JSON logging with `correlation_id` propagation (`backend/app/core/logging.py`, `backend/app/main.py`).
- Defined typed domain models (`Review`, `ReviewStatus`, `ReviewStage`, `FileRecord`, `Symbol`, `Evidence`, `Finding`, `ReviewEvent`, `ErrorEnvelope`) in `backend/app/schemas/`.
- Defined modular `Protocol` interfaces (`RepositoryProvider`, `ParserAdapter`, `EmbeddingProvider`, `VectorStore`, `AnalyzerAdapter`, `LLMProvider`, `EventPublisher`) in `backend/app/core/interfaces.py`.
- Configured `GET /api/health` and minimal React/Vite/Tailwind UI shell verifying backend connectivity with zero fake results.

---

## Phase 1 — Public GitHub Ingestion

**Date:** 2026-11-28
**Status:** Complete

### Scope
- Implemented strict public GitHub URL validation (`backend/app/services/github/url_validator.py`) rejecting non-HTTPS schemes, non-GitHub hosts, IP/localhost SSRF, credentials, custom ports, query/fragment, and path traversal.
- Implemented `GitHubRepositoryProvider` (`backend/app/services/github/github_provider.py`) for metadata & immutable commit SHA resolution (`follow_redirects=False`), isolated git checkout (`core.hooksPath=devnull`, `protocol.file.allow=never`, `submodule.recurse=false`, `shell=False`, timeout), and guaranteed workspace cleanup.
- Implemented `inventory_repository` (`backend/app/repository/inventory.py`) with language/coverage-tier classification (`deep`, `partial`, `inventory_only`), manifest/config/test detection without execution, symlink/traversal guards, binary/generated exclusions, and file/byte/count limits.
- Added unit tests in `tests/test_github_ingestion.py` and `tests/test_repository_inventory.py`.

---

## Phase 2 — Parsing and Cross-File Graph

**Date:** 2026-11-28
**Status:** Complete

### Scope
- Implemented `TreeSitterAdapter` (`backend/app/parsing/tree_sitter_adapter.py`) using `tree-sitter-language-pack` (with `python_ast` and `LexicalFallbackAdapter` fallbacks) extracting 1-based symbol spans, imports, call sites, inheritance, and syntax errors.
- Implemented `ParserRegistry` (`backend/app/parsing/registry.py`) isolating per-file parse errors across Python, JS, TS, Java, C++, C, Go, Rust, and unknown languages.
- Implemented `CodeGraph` and `build_code_graph` (`backend/app/graph/relationship_graph.py`) resolving `IMPORTS`, `CALLS`, `INHERITS`, and `TESTS` edges with confidence scores and provenance.
- Added `tests/test_parsing_and_graph.py`.


---

## Phase 3 — RAG Index

**Date:** 2026-11-28
**Status:** Complete

### Scope
- Implemented secret redaction (`backend/app/rag/secret_redactor.py`) masking API keys, tokens, and credential literals before chunking/embedding/indexing.
- Implemented semantic-boundary chunker (`backend/app/rag/chunker.py`) preserving 1-based line spans, `review_id`, `commit_sha`, `file_path`, `language`, `symbol`, `parent_symbol`, `imports`, `content_hash`, and `chunker_version`.
- Implemented `DeterministicHashEmbeddingProvider` and `GeminiEmbeddingProvider` (`backend/app/rag/embeddings.py`).
- Implemented `ChromaVectorStore` (`backend/app/rag/vector_store.py`) with `needs_reindex` versioning across `(review_id, commit_sha, embedding_model, chunker_version)`.
- Implemented `SQLiteLexicalStore` (`backend/app/rag/lexical_store.py`) using FTS5 (`chunks_fts`) for exact identifier and symbol search.
- Implemented `HybridRetriever` (`backend/app/rag/hybrid_retriever.py`) fusing vector similarity, lexical FTS5, symbol lookup, and `CodeGraph` 1-hop cross-file/test expansion.
- Added unit tests in `tests/test_rag_index.py`.


---

## Phase 4 — Static Analysis and Autonomous Investigation

**Date:** 2026-11-28
**Status:** Complete

### Scope
- Implemented safe trusted-binary subprocess runner (`backend/app/analysis/runner.py`) enforcing `shell=False`, fixed arguments, timeouts, and output byte caps without executing repository scripts or tests.
- Implemented `RuffAnalyzerAdapter` (`backend/app/analysis/ruff_adapter.py`) and built-in `PythonASTSecurityAnalyzer` (`backend/app/analysis/python_ast_analyzer.py`) normalizing diagnostics into grounded `Finding` + `Evidence` objects.
- Implemented `AnalyzerRegistry` (`backend/app/analysis/registry.py`) isolating missing tools, timeouts, and per-adapter failures.
- Implemented `GeminiLLMAdapter` (`backend/app/investigation/llm_adapter.py`) as the sole structured Gemini gateway with `tenacity` retries, timeout, token/call tracking, and strict Pydantic JSON validation (`LLMResponseError` on malformed output).
- Implemented `build_investigation_tasks` (`backend/app/investigation/planner.py`) and `AutonomousInvestigator` (`backend/app/investigation/runner.py`) with hybrid RAG retrieval, `<untrusted_repository_code>` prompt-injection isolation, `preconditions`/`counter_evidence` fields, and hard task/call/token/wall-time budgets.
- Added unit tests in `tests/test_analyzers_and_investigation.py`.


---

## Phase 5 — Validation and Fix Proposals

**Date:** 2026-11-28
**Status:** Complete

### Scope
- Added optional `patch_status` field to `Finding` (`backend/app/schemas/finding.py`).
- Implemented disposable-copy unified diff validator (`backend/app/validation/patch_validator.py`) rejecting path traversal, out-of-repo targets, hunk mismatches, and syntax-invalid Python patches without ever mutating the original checkout.
- Implemented finding & evidence validator (`backend/app/validation/finding_validator.py`) verifying relative paths, 1-based line ranges, source-matched evidence excerpts, confidence/counter-evidence rules, and cross-source (`HYBRID`) deduplication.
- Added unit tests in `tests/test_validation_and_patches.py`.


---

## Phase 6 — API, SSE Streaming, Persistence, and Frontend UI

**Date:** 2026-11-28
**Status:** Complete

### Scope
- Implemented SQLite ORM models (`backend/app/db/models.py`) for reviews, redacted file snapshots, findings, and persisted SSE events.
- Implemented `ReviewEventBus` (`backend/app/services/event_bus.py`) with DB persistence, live `asyncio.Queue` streaming, and `Last-Event-ID` replay.
- Implemented `ReviewOrchestrator` (`backend/app/services/review_orchestrator.py`) coordinating URL validation, metadata resolution, pinned snapshot checkout, inventory, parsing/graph, hybrid RAG indexing, static analysis, bounded AI investigation, validation, persistence, cancellation checks, and guaranteed cleanup.
- Implemented FastAPI endpoints (`backend/app/api/routes/reviews.py`) for `POST /api/reviews`, `GET /api/reviews/{id}`, `GET /api/reviews/{id}/events` (SSE), `GET /api/reviews/{id}/findings`, `GET /api/reviews/{id}/files`, `GET /api/reviews/{id}/files/content`, and `POST /api/reviews/{id}/cancel` with strict UUID and relative-path validation.
- Built React UI (`frontend/src/App.tsx`, `frontend/src/components/CodeViewer.tsx`, `frontend/src/services/api.ts`, `frontend/src/types/review.ts`) with URL submission, cancellation, live SSE progress timeline, metadata/coverage/limitations display, severity/language filters, finding detail pane, and Monaco editor with exact line navigation.
- Added end-to-end backend (`tests/test_reviews_api_and_sse.py`) and frontend (`src/App.test.tsx`) tests.


---

## Phase 7 — Evaluation and Release

**Date:** 2026-11-28
**Status:** Complete

### Scope
- Created evaluation benchmark suite (`backend/tests/test_evaluation_suite.py`) measuring cross-file symbol resolution, hybrid retrieval recall@8, line accuracy, false positives on clean fixtures, disposable patch applicability, and latency.
- Updated `README.md` with architecture overview, local setup, explicit Deep/Partial/Inventory-Only language support disclosures, and known limitations.
- Created `docs/ACCEPTANCE_CHECKLIST.md` documenting verified acceptance criteria and evaluation results.
