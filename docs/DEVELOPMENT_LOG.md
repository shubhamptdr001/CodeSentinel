# Development Log — CodeSentinel

---

## Phase 1 — Project Setup

**Date:** 2026-11-28
**Status:** In progress

### Scope

- Inspect workspace and installed tools.
- Create folder structure.
- Configure frontend and backend.
- Set up dependencies and environment-variable examples.
- Create FastAPI health endpoint.
- Create minimal React/Vite shell.
- Verify frontend/backend communication.
- Add setup README and baseline tests.

### Environment

| Tool | Version | Location |
|---|---|---|
| Python | 3.13.0 | `C:\Users\shubh\AppData\Local\Programs\Python\Python313\python.exe` |
| pip | 25.2 | via venv |
| Node.js | 22.14.0 | system PATH |
| npm | 10.9.2 | system PATH |
| git | 2.52.0 | system PATH |

### Files created

**Backend:**
- `backend/.env.example`
- `backend/.gitignore`
- `backend/requirements.txt`
- `backend/pytest.ini`
- `backend/app/__init__.py`
- `backend/app/main.py`
- `backend/app/core/__init__.py`
- `backend/app/core/config.py`
- `backend/app/api/__init__.py`
- `backend/app/api/routes/__init__.py`
- `backend/app/api/routes/health.py`
- `backend/tests/__init__.py`
- `backend/tests/test_health.py`

**Frontend:**
- `frontend/package.json`
- `frontend/index.html`
- `frontend/vite.config.ts`
- `frontend/tsconfig.json` / `tsconfig.app.json` / `tsconfig.node.json`
- `frontend/tailwind.config.js`
- `frontend/postcss.config.js`
- `frontend/.gitignore`
- `frontend/src/index.css`
- `frontend/src/main.tsx`
- `frontend/src/App.tsx`
- `frontend/src/services/api.ts`
- `frontend/src/test/setup.ts`
- `frontend/src/test/App.test.tsx`

**Docs:**
- `docs/ARCHITECTURE.md`
- `docs/API.md`
- `docs/TESTING.md`
- `docs/DEVELOPMENT_LOG.md`

**Root:**
- `.gitignore`
- `.env.example`
- `README.md`

### Dependencies added

**Backend:**
```
fastapi==0.115.6
uvicorn[standard]==0.32.1
pydantic==2.10.3
pydantic-settings==2.7.0
python-dotenv==1.0.1
pytest==8.3.4
httpx==0.28.1
```

**Frontend:**
```
react ^18.3.1, react-dom ^18.3.1,
@monaco-editor/react ^4.6.0, axios ^1.7.9, lucide-react ^0.469.0
(dev) vite ^6, typescript ^5.7, tailwindcss ^3.4, vitest ^2.1,
      @testing-library/react ^16, @testing-library/jest-dom ^6.6
```

### Security considerations

- `GEMINI_API_KEY` not stored; placeholder only in `.env.example`
- Vite dev proxy routes `/api` to backend — no credentials in frontend
- CORS restricted to `FRONTEND_ORIGIN` env var
- `backend/venv/` and `backend/.env` excluded from git
- No code execution anywhere in Phase 1

### Known limitations

- Python not on system PATH in sandbox; full path used for venv commands
- Phase 1 has no review functionality — health endpoint only

### Test/build results

- Backend `pytest`: 7 passed in 1.04s
- Frontend `vitest run`: 4 passed in 7.80s
- Frontend `tsc --noEmit`: 0 errors

---

## Phase 2 — Backend Foundation

**Date:** 2026-11-28
**Status:** Complete

### Scope

- Define Pydantic schemas (`Finding`, `SeverityStatistics`, `ReviewRequest`, `ReviewResponse`, `ReviewSummary`, `ErrorDetail`, enums).
- Implement language detection (`explicit` -> `filename` extension -> `syntax` heuristics -> `ambiguous` below `0.60` threshold).
- Implement `BaseAnalyzer` abstract interface with input validation, availability check, controlled temp directory, `shell=False` subprocess execution, timeout handling, output size bounding, and line clamping.
- Implement analyzer registry (`register`, `get`, `available_languages`, `is_registered`).
- Write unit tests for schemas, language detection, base analyzer, and registry.

### Files created

- `backend/app/schemas/__init__.py`
- `backend/app/schemas/finding.py`
- `backend/app/schemas/review.py`
- `backend/app/schemas/errors.py`
- `backend/app/detection/__init__.py`
- `backend/app/detection/language_detector.py`
- `backend/app/analyzers/__init__.py`
- `backend/app/analyzers/base.py`
- `backend/app/analyzers/registry.py`
- `backend/tests/test_schemas.py`
- `backend/tests/test_language_detection.py`
- `backend/tests/test_analyzers.py`

### Dependencies added

None (uses existing Phase 1 dependencies).

### Security considerations

- Language detection uses regex/string heuristics only; never executes or imports submitted code.
- `BaseAnalyzer` enforces `shell=False`, `TemporaryDirectory` cleanup, `MAX_SOURCE_BYTES`, `ANALYZER_TIMEOUT_SECONDS`, and `MAX_ANALYZER_OUTPUT_BYTES`.

### Test/build results

- Backend `pytest`: 66 passed in 1.95s (7 health + 19 schema + 23 language detection + 17 analyzer/registry tests)

---

## Phase 3 — Static Analysis

**Date:** 2026-11-28
**Status:** Complete

### Scope

- Implement `PythonAnalyzer` (`backend/app/analyzers/python_analyzer.py`) using Ruff (`--output-format json`).
- Implement `CppAnalyzer` (`backend/app/analyzers/cpp_analyzer.py`) using clang-tidy.
- Implement `JavaAnalyzer` (`backend/app/analyzers/java_analyzer.py`) using PMD (`-f json`).
- Implement `JavaScriptAnalyzer` (`backend/app/analyzers/javascript_analyzer.py`) using ESLint (`--format json`) with an isolated flat config in the temporary directory.
- Register all 4 analyzers in `backend/app/analyzers/__init__.py`.
- Write independent unit/integration tests for each analyzer covering clean code, findings, syntax errors, missing tools, malformed output, and timeouts.

### Files created/modified

- `backend/app/analyzers/python_analyzer.py`
- `backend/app/analyzers/cpp_analyzer.py`
- `backend/app/analyzers/java_analyzer.py`
- `backend/app/analyzers/javascript_analyzer.py`
- `backend/app/analyzers/__init__.py`
- `backend/requirements.txt` (added `ruff==0.8.4`)
- `backend/tests/test_python_analyzer.py`
- `backend/tests/test_cpp_analyzer.py`
- `backend/tests/test_java_analyzer.py`
- `backend/tests/test_javascript_analyzer.py`

### Dependencies added

- `ruff==0.8.4` (installed in `backend/venv`)

### Security considerations

- All analyzers inherit `BaseAnalyzer`'s `shell=False`, `TemporaryDirectory` isolation, `ANALYZER_TIMEOUT_SECONDS`, and `MAX_ANALYZER_OUTPUT_BYTES`.
- Submitted code is never executed; ESLint runs with a self-contained flat config inside the temp directory.

### Known limitations

- `ruff` (v0.8.4) and `eslint` (v9.39.5 via `frontend/node_modules/.bin`) are installed and tested live; `clang-tidy` and `pmd` are not installed on the local machine, so their tests use mocked subprocess outputs and real missing-tool fallback behavior.

---

## Phase 4 — AI Integration

**Date:** 2026-11-28
**Status:** Complete

### Scope

- Implement `BaseAIProvider` interface and typed exceptions (`AIProviderError`, `AIUnavailableError`, `AITimeoutError`, `AIInvalidOutputError`) in `backend/app/ai/base.py`.
- Implement language-aware prompt builder (`backend/app/ai/prompts/review_prompt.py`) with line-numbered source formatting and untrusted-data system instructions.
- Implement `GeminiAIProvider` (`backend/app/ai/gemini_provider.py`) using `google-genai`, low-variance `temperature=0.1`, structured JSON output schema, timeout enforcement, and Pydantic validation.
- Implement finding validation (`backend/app/review/finding_validator.py`) and deduplication (`backend/app/review/deduplicator.py`).
- Write deterministic mocked unit tests for all AI, validation, and deduplication failure/success scenarios.

### Files created/modified

- `backend/app/ai/__init__.py`
- `backend/app/ai/base.py`
- `backend/app/ai/gemini_provider.py`
- `backend/app/ai/prompts/__init__.py`
- `backend/app/ai/prompts/review_prompt.py`
- `backend/app/review/__init__.py`
- `backend/app/review/finding_validator.py`
- `backend/app/review/deduplicator.py`
- `backend/requirements.txt` (added `google-genai==1.5.0`)
- `backend/tests/test_ai_provider.py`
- `backend/tests/test_finding_validator.py`
- `backend/tests/test_deduplicator.py`

### Dependencies added

- `google-genai==1.5.0` (installed in `backend/venv`)

### Security considerations

- System instruction explicitly treats submitted source code, comments, and strings as untrusted data.
- `GEMINI_API_KEY` is never logged or included in exception messages.
- Malformed or schema-invalid AI responses raise `AIInvalidOutputError` instead of being silently accepted.

---

## Phase 5 — Review Orchestration and Persistence

**Date:** 2026-11-28
**Status:** Complete

### Scope

- Configure SQLAlchemy engine, session factory, and startup table initialization (`backend/app/db/base.py`, `backend/app/db/session.py`).
- Define `ReviewRecord` ORM model (`backend/app/models/review.py`) separate from Pydantic API schemas.
- Implement `ReviewOrchestrator` (`backend/app/review/orchestrator.py`) coordinating detection, static analysis, AI review, validation, deduplication, statistics, and partial/total failure semantics.
- Implement `ReviewService` (`backend/app/services/review_service.py`) for review creation, listing, and retrieval.
- Implement `POST /api/v1/review`, `GET /api/v1/reviews`, and `GET /api/v1/reviews/{review_id}` (`backend/app/api/routes/reviews.py`) and mount in `backend/app/main.py`.
- Resolve `backend/.env` path relative to `config.py` so settings load regardless of working directory.
- Write end-to-end backend tests (`backend/tests/test_reviews_api.py`).

### Files created/modified

- `backend/app/core/config.py`
- `backend/app/db/__init__.py`
- `backend/app/db/base.py`
- `backend/app/db/session.py`
- `backend/app/models/__init__.py`
- `backend/app/models/review.py`
- `backend/app/review/orchestrator.py`
- `backend/app/services/__init__.py`
- `backend/app/services/review_service.py`
- `backend/app/api/routes/reviews.py`
- `backend/app/main.py`
- `backend/requirements.txt` (added `sqlalchemy==2.0.36`)
- `backend/tests/test_reviews_api.py`

### Dependencies added

- `sqlalchemy==2.0.36` (installed in `backend/venv`)

---

## Phase 6 — Frontend

**Date:** 2026-11-28
**Status:** Complete

### Scope

- Define TypeScript review/finding interfaces (`frontend/src/types/review.ts`).
- Extend Axios client (`frontend/src/services/api.ts`) with `submitReview`, `listReviews`, and `getReview`.
- Implement dark developer-focused dashboard components:
  - `Header` (`frontend/src/components/layout/Header.tsx`)
  - `CodeEditorPanel` with Monaco Editor, language selector, filename hint, Review Code, and Clear Code (`frontend/src/components/editor/CodeEditorPanel.tsx`)
  - `SeverityStatsBar` (`frontend/src/components/review/SeverityStatsBar.tsx`)
  - `FindingCard` with clickable line jump and suggested code (`frontend/src/components/review/FindingCard.tsx`)
  - `ReviewResultsPanel` with loading, error, empty, ambiguous-language, and findings views (`frontend/src/components/review/ReviewResultsPanel.tsx`)
  - `HistoryDrawer` (`frontend/src/components/review/HistoryDrawer.tsx`)
- Wire everything in `frontend/src/App.tsx` using real backend responses only.
- Write Vitest + React Testing Library component tests (`frontend/src/test/App.test.tsx`).

### Files created/modified

- `frontend/src/types/review.ts`
- `frontend/src/services/api.ts`
- `frontend/src/components/layout/Header.tsx`
- `frontend/src/components/editor/CodeEditorPanel.tsx`
- `frontend/src/components/review/SeverityStatsBar.tsx`
- `frontend/src/components/review/FindingCard.tsx`
- `frontend/src/components/review/ReviewResultsPanel.tsx`
- `frontend/src/components/review/HistoryDrawer.tsx`
- `frontend/src/App.tsx`
- `frontend/src/test/App.test.tsx`

---

## Phase 7 — Integration and Quality

**Date:** 2026-11-28
**Status:** Complete

### Scope

- Create 4-language benchmark dataset (`backend/tests/fixtures/benchmark_dataset.py`) and evaluator (`backend/tests/test_benchmark.py`) measuring precision, recall, false positives, and line accuracy.
- Create 4-language end-to-end integration tests (`backend/tests/test_four_languages_e2e.py`).
- Tune `language_detector.py` syntax scoring (`_STRONG_SIGNAL_TARGET = 6.0`, `_MIN_MARGIN = 0.15`) so concise 3–4 line snippets auto-detect reliably while ambiguous snippets still return `AMBIGUOUS`.
- Perform security audit across backend & frontend.
- Run complete backend and frontend test suites, linters, and production build.
- Finalize `README.md` and `docs/`.

### Files created/modified

- `backend/app/detection/language_detector.py`
- `backend/tests/fixtures/__init__.py`
- `backend/tests/fixtures/benchmark_dataset.py`
- `backend/tests/test_benchmark.py`
- `backend/tests/test_four_languages_e2e.py`
- `docs/DEVELOPMENT_LOG.md`
- `docs/TESTING.md`
- `README.md`
