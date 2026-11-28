# Testing Strategy — CodeSentinel

> Phase 1 baseline. Update as tests are added.

## Backend (pytest)

- **Framework:** pytest 8.3.4
- **HTTP client:** httpx via `fastapi.testclient.TestClient`
- **Config:** `backend/pytest.ini`
- **Test root:** `backend/tests/`

### Phase 1 coverage

| Test file | What it covers |
|---|---|
| `tests/test_health.py` | GET /api/v1/health: status 200, body fields, content-type |

### Rules

- Tests must actually execute and produce a result — never claim pass without running.
- No live Gemini API calls in automated tests — use deterministic mocks.
- No hardcoded review results.
- Each phase adds tests before its feature is considered done.

## Frontend (vitest + RTL)

- **Framework:** vitest 2.x
- **Component testing:** @testing-library/react 16.x + @testing-library/jest-dom
- **Environment:** jsdom (via vite.config.ts test.environment)
- **Setup:** `frontend/src/test/setup.ts`
- **Test files:** `*.test.tsx` co-located in `src/test/`

### Phase 1 coverage

| Test file | What it covers |
|---|---|
| `src/test/App.test.tsx` | Header render, loading state, success state, error state |

### Rules

- API module is mocked in all component tests.
- No real HTTP calls from frontend tests.
- All mocked responses use the same schema as the real API.

## Benchmark dataset (Phase 7)

A benchmark dataset with known findings per language will be created in Phase 7 to evaluate precision, recall, false positives, and line accuracy.

### Phase 2 coverage

| Test file | What it covers |
|---|---|
| `tests/test_schemas.py` | Finding validation, SeverityStatistics counts, ReviewRequest constraints |
| `tests/test_language_detection.py` | Explicit selection, extension mapping, syntax heuristics, ambiguous input |
| `tests/test_analyzers.py` | BaseAnalyzer validation, availability, timeout, line clamping, registry |

### Phase 3 coverage

| Test file | What it covers |
|---|---|
| `tests/test_python_analyzer.py` | Real Ruff execution (clean, findings, syntax error) + missing tool, malformed JSON, timeout |
| `tests/test_cpp_analyzer.py` | Mocked clang-tidy (clean, warnings/errors/notes, missing tool, malformed output, timeout) |
| `tests/test_java_analyzer.py` | Mocked PMD (class filename, clean, violations, missing tool, malformed JSON, timeout) |
| `tests/test_javascript_analyzer.py` | Real ESLint execution (clean, eval/undef, syntax error) + mocked missing tool, malformed JSON, timeout |

### Phase 4 coverage

| Test file | What it covers |
|---|---|
| `tests/test_ai_provider.py` | Prompt builder, untrusted-data framing, mocked Gemini valid JSON, invalid JSON, schema errors, missing key, API failure, timeout |
| `tests/test_finding_validator.py` | Line range validation (`1..N`), out-of-range normalization to `None`, whitespace stripping |
| `tests/test_deduplicator.py` | Static+AI overlap merging preserving evidence, distinct findings preserved, severity/line sorting |

### Phase 5 coverage

| Test file | What it covers |
|---|---|
| `tests/test_reviews_api.py` | End-to-end `POST /api/v1/review`, `GET /api/v1/reviews`, `GET /api/v1/reviews/{review_id}`, 404, 400/422, 413, partial/total failure semantics, ambiguous detection, isolated SQLite persistence |

### Phase 6 coverage

| Test file | What it covers |
|---|---|
| `src/test/App.test.tsx` | Header & API health badge, language options & empty state, review submission & findings rendering, error handling, clear code reset, history drawer & detail loading |

### Phase 7 coverage

| Test file | What it covers |
|---|---|
| `tests/test_benchmark.py` | 8-case 4-language benchmark evaluating precision (1.0), recall (1.0), false positives (0), and line accuracy (1.0) |
| `tests/test_four_languages_e2e.py` | Auto-detection + full review pipeline for Python, JavaScript, C++, and Java |
