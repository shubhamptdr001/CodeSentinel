# Phase 7 Acceptance Checklist — CodeSentinel

**Date:** 2026-11-28  
**Release Target:** Revised Autonomous Public GitHub Code Review Architecture

## 1. Functional & Architectural Criteria

- [x] **Public GitHub URL validation & SSRF protection:** Rejects non-HTTPS, non-`github.com`, private/loopback IPs, credentials, custom ports, and path traversal (`tests/test_github_ingestion.py`).
- [x] **Immutable commit pinning & isolated checkout:** Resolves commit SHA and checks out with `core.hooksPath=devnull`, `protocol.file.allow=never`, `submodule.recurse=false`, `shell=False`, and guaranteed temp-dir cleanup (`tests/test_github_ingestion.py`).
- [x] **Zero repository code execution:** Never runs repo scripts, builds, or tests; verified by `tests/test_security_controls.py` (`test_no_shell_true_or_eval_exec_in_backend_app`).
- [x] **Repository inventory & coverage tiers:** Classifies `deep`, `partial`, `inventory_only`; enforces `max_file_count` and `max_total_source_bytes` (`tests/test_repository_inventory.py`).
- [x] **Multi-language parsing & cross-file graph:** Extracts 1-based symbol spans and `IMPORTS`/`CALLS`/`INHERITS`/`TESTS` edges with error isolation (`tests/test_parsing_and_graph.py`).
- [x] **Secret redaction & Hybrid RAG:** Redacts API keys/tokens/passwords before chunking/embedding/prompting; supports ChromaDB vector + SQLite FTS5 lexical + `CodeGraph` expansion (`tests/test_rag_index.py`).
- [x] **Static analysis & bounded AI investigation:** Isolates missing/timed-out analyzers; wraps untrusted code in `<untrusted_repository_code>` tags; enforces structured JSON, `preconditions`, `counter_evidence`, and call/token/time caps (`tests/test_analyzers_and_investigation.py`).
- [x] **Evidence & disposable patch validation:** Rejects fake paths, out-of-range lines, and mismatched excerpts; validates unified diffs on disposable temp copies without mutating checkout (`tests/test_validation_and_patches.py`).
- [x] **API, SSE streaming, cancellation & UI:** `POST /api/reviews`, `GET /api/reviews/{id}`, `GET /api/reviews/{id}/events`, `GET /api/reviews/{id}/findings`, `GET /api/reviews/{id}/files`, `GET /api/reviews/{id}/files/content`, `POST /api/reviews/{id}/cancel`, and React + Monaco UI (`tests/test_reviews_api_and_sse.py`, `frontend/src/App.test.tsx`).

## 2. Evaluation Benchmark (`tests/test_evaluation_suite.py`)

Measured on the pinned multi-file defect fixture (`src/auth.py`, `src/api.py`, `tests/test_auth.py`) and clean negative fixture (`src/math_utils.py`):

| Metric | Result |
| :--- | :--- |
| Cross-file symbol resolution | **Resolved** (`src/api.py` → `src/auth.py`) |
| Hybrid retrieval recall@8 | **1.00** (`src/auth.py` and `tests/test_auth.py` both retrieved) |
| Line accuracy (planted defects) | **Exact** (`src/auth.py:2`, `src/api.py:6`) |
| Clean negative fixture false positives | **0** |
| Disposable patch applicability | **Valid** (original checkout unchanged) |
| End-to-end fixture latency | **< 15s** |

## 3. Release Blockers

- None. All backend lint (`ruff`), typecheck (`mypy`), security/unit/evaluation tests (`pytest`), and frontend lint/build/unit tests (`eslint`, `tsc -b && vite build`, `vitest run`) pass.
