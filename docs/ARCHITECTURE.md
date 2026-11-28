# Architecture — CodeSentinel

> Phase 1 baseline. Update when architecture changes.

## 1. High-level flow

```text
React UI (Monaco)
    |
    | POST /api/v1/review
    v
FastAPI API / request validation
    |
    v
Language Detection
    |
    v
Review Orchestrator
    |-----------------------------|
    v                             v
Analyzer Registry            AI Provider Interface
    |                             |
    v                             v
BaseAnalyzer implementations    Gemini Provider
    |                             |
    v                             v
Static findings              AI findings
    |-----------------------------|
                 |
                 v
       Finding validation
                 |
                 v
       Finding deduplication
                 |
                 v
       Statistics + summary
                 |
                 v
       SQLAlchemy / SQLite
                 |
                 v
       Standardized API response
```

## 2. Backend layout

```text
backend/
  app/
    main.py              ← App factory + CORS + router mounting only
    core/
      config.py          ← pydantic-settings; all settings via env vars
    api/
      routes/
        health.py        ← GET /api/v1/health
        reviews.py       ← POST /api/v1/review, GET /api/v1/reviews (Phase 5)
    schemas/             ← Pydantic request/response models (Phase 2)
    models/              ← SQLAlchemy ORM models (Phase 5)
    db/                  ← Session and base (Phase 5)
    detection/           ← Language detector (Phase 2)
    analyzers/           ← BaseAnalyzer + per-language (Phase 2–3)
    ai/                  ← Provider interface + Gemini (Phase 4)
    review/              ← Orchestrator, validator, deduplicator (Phase 5)
    services/            ← Review service (Phase 5)
  tests/
    unit/
    integration/
    fixtures/
  requirements.txt
  .env.example
```

## 3. Frontend layout

```text
frontend/
  src/
    App.tsx              ← Root component
    main.tsx             ← Entry point
    services/
      api.ts             ← Axios client
    components/          ← (Phase 6)
    types/               ← (Phase 2+)
    test/
      setup.ts
      App.test.tsx
```

## 4. Core interfaces (to be implemented in later phases)

### BaseAnalyzer (Phase 2–3)
- `language_id: str`
- `check_availability() -> AvailabilityResult`
- `analyze(source: str) -> list[Finding]`
- Never executes submitted code
- Uses `subprocess.run(args_list, shell=False, timeout=...)`
- Writes to controlled temp dir; cleans up after itself

### Analyzer registry (Phase 2)
- Maps language identifier → analyzer class
- Adding a language requires only a new analyzer + registration

### AI provider (Phase 4)
- Interface: `review(source: str, language: str) -> list[Finding]`
- Gemini implementation: system-instruction enforces data-not-instructions framing
- Validates response with Pydantic; raises typed error on failure

### Review orchestrator (Phase 5)
- Coordinates: detection → static analysis → AI review → validation → dedup → stats → persist → respond
- Independent of FastAPI request objects

## 5. Persistence (Phase 5)
- SQLAlchemy models separate from Pydantic schemas
- Findings stored as JSON column
- UTC timestamps in DB; ISO 8601 in API responses
- Never stores API keys; never logs full source code by default

## 6. Security decisions

| Requirement | Implementation |
|---|---|
| Never execute submitted code | Analyzers write source to temp file, pass to tool via argv |
| No shell injection | `shell=False` on all subprocess calls |
| Credentials never in frontend | Backend reads `GEMINI_API_KEY` from env; Vite proxy hides backend URL |
| Input size limit | `MAX_SOURCE_BYTES` enforced in request validation |
| Analyzer timeouts | Per-analyzer `ANALYZER_TIMEOUT_SECONDS` enforced by subprocess |
| Temp file cleanup | `tempfile.TemporaryDirectory()` context manager |
| AI output trust | Pydantic validation; malformed responses raise, not silently accept |
| Source code as instructions | System instruction explicitly treats code as untrusted data |

## 7. Phase 1 decisions

- Python 3.13 at `C:\Users\shubh\AppData\Local\Programs\Python\Python313\python.exe`
- Virtual env at `backend/venv/`
- Vite dev server proxies `/api` to `http://127.0.0.1:8000` (avoids CORS in development)
- Production CORS: `FRONTEND_ORIGIN` env var, defaults to `http://localhost:5173`
- Node 22 / pnpm for frontend package management
