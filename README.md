# CodeSentinel

**Multi-Language Autonomous Code Review Agent**

CodeSentinel is a full-stack, AI-assisted code review web application that combines deterministic static analysis with structured LLM reasoning to detect bugs, security vulnerabilities, performance bottlenecks, and maintainability issues across **Python**, **C++**, **Java**, and **JavaScript**.

---

## Key Features

- **Multi-Language Support:** Supports **Python**, **C++**, **Java**, and **JavaScript** with explicit selection, filename hints, and syntax-based auto-detection (plus mismatch validation if selected language conflicts with submitted code).
- **Hybrid Analysis Pipeline:** Pairs language-specific static analyzers with structured **Google Gemini** review, then validates line references and deduplicates overlapping findings without losing evidence.
- **Standardized Finding Schema:** Every finding includes `title`, `severity` (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`, `INFO`), `category` (`BUG`, `SECURITY`, `PERFORMANCE`, `QUALITY`, `MAINTAINABILITY`), `line`, `source` (`STATIC_ANALYSIS` / `AI_ANALYSIS`), `description`, `suggestion`, and optional `suggested_code`.
- **Graceful Degradation:** Explicitly reports tool availability (`ok`, `unavailable`, `timeout`, `error`, `skipped`) and supports partial results when one analysis layer is unavailable.
- **Interactive Developer Dashboard:** Dark-themed React + Monaco Editor UI with clickable line references, severity statistics, and persisted review history backed by SQLite.

---

## Architecture

```text
React UI (Monaco Editor)
        │
        │  POST /api/v1/review
        ▼
FastAPI API Layer (Input & Size Validation)
        │
        ▼
Language Detection & Mismatch Check
        │
        ▼
Review Orchestrator
   ├──► Analyzer Registry ──► Ruff (Python) / clang-tidy (C++) / PMD (Java) / ESLint (JS)
   └──► AI Provider Interface ──► Gemini Provider (Structured JSON + Pydantic Validation)
        │
        ▼
Finding Validator (Line Clamping) ──► Deduplicator ──► Severity Statistics
        │
        ▼
SQLAlchemy / SQLite Persistence ──► Standardized JSON Response
```

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, Monaco Editor, Axios, Lucide React |
| **Backend** | Python 3.13, FastAPI, Pydantic v2, SQLAlchemy, SQLite |
| **Static Analysis** | Ruff (Python), Clang-Tidy (C++), PMD (Java), ESLint (JavaScript) |
| **AI Review** | Google Gemini API (`google-genai` SDK) via replaceable `BaseAIProvider` |
| **Testing & Linting** | Pytest, Vitest, React Testing Library, Ruff |

---

## Getting Started

### Prerequisites

- **Python** 3.13+
- **Node.js** 22+ and **pnpm**
- **Google Gemini API Key** (for AI-powered review)
- Optional CLI tools on `PATH` for full local static analysis:
  - `ruff` (installed automatically in `backend/venv`)
  - `eslint` (available via `frontend/node_modules/.bin`)
  - `clang-tidy` (for C++ static analysis)
  - `pmd` (for Java static analysis)

### 1. Backend Setup

```powershell
cd backend
python -m venv venv

# Windows
.\venv\Scripts\activate
# macOS/Linux
source venv/bin/activate

pip install -r requirements.txt
copy .env.example .env
```

Edit `backend/.env` and set your Gemini API key:

```env
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
```

Start the backend server:

```powershell
uvicorn app.main:app --reload
```

- API base URL: `http://127.0.0.1:8000`
- Health check: `http://127.0.0.1:8000/api/v1/health`
- Swagger docs: `http://127.0.0.1:8000/api/docs`

### 2. Frontend Setup

In a new terminal:

```powershell
cd frontend
pnpm install
pnpm dev
```

- Dashboard URL: `http://localhost:5173` (Vite proxies `/api/*` to `http://127.0.0.1:8000`).

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/v1/health` | Service liveness and runtime metadata |
| `POST` | `/api/v1/review` | Submit source code (`source_code`, optional `language`, optional `filename`) for review |
| `GET` | `/api/v1/reviews` | List recent persisted reviews (paginated) |
| `GET` | `/api/v1/reviews/{review_id}` | Retrieve full details for a persisted review |

See [docs/API.md](docs/API.md) for full request/response schemas and status codes.

---

## Security Design

- **Zero Code Execution:** User-submitted code and AI-suggested fixes are never executed, imported, or evaluated.
- **Hardened Subprocess Execution:** Static analyzers run with `shell=False`, predefined argument lists, bounded output (`MAX_ANALYZER_OUTPUT_BYTES`), execution timeouts (`ANALYZER_TIMEOUT_SECONDS`), and isolated `TemporaryDirectory` cleanup.
- **Prompt Injection Defense:** System instructions explicitly treat submitted source code, comments, and strings as untrusted data.
- **Credential Isolation:** `GEMINI_API_KEY` is read exclusively on the backend from environment variables, never exposed to the frontend, and never stored in SQLite or logs.
- **Input Limits:** Requests exceeding `MAX_SOURCE_BYTES` (default 512 KiB) are rejected with HTTP `413`.

---

## Testing & Verification

### Backend

```powershell
cd backend
.\venv\Scripts\ruff.exe check app tests
.\venv\Scripts\pytest.exe -v
```

### Frontend

```powershell
cd frontend
pnpm run test:run
pnpm run build
```

---

## Project Structure

```text
CodeSentinel/
├── backend/
│   ├── app/
│   │   ├── ai/              # BaseAIProvider, GeminiAIProvider, language-aware prompts
│   │   ├── analyzers/       # BaseAnalyzer, registry, Ruff/clang-tidy/PMD/ESLint analyzers
│   │   ├── api/routes/      # Health and review endpoints
│   │   ├── core/            # Environment configuration (pydantic-settings)
│   │   ├── db/              # SQLAlchemy engine, session, Base
│   │   ├── detection/       # Extension & syntax-based language detector + mismatch check
│   │   ├── models/          # SQLAlchemy ORM models
│   │   ├── review/          # Orchestrator, finding validator, deduplicator
│   │   └── schemas/         # Pydantic request/response/finding schemas
│   └── tests/               # Unit, integration, E2E, and 4-language benchmark tests
├── frontend/
│   └── src/
│       ├── components/      # Header, Monaco CodeEditorPanel, ReviewResultsPanel, FindingCard, HistoryDrawer
│       ├── services/        # Axios API client
│       ├── types/           # TypeScript interfaces
│       └── test/            # Vitest + React Testing Library tests
└── docs/                    # Architecture, API contract, testing strategy, development log
```

---

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [API Contract](docs/API.md)
- [Testing Strategy](docs/TESTING.md)
- [Development Log](docs/DEVELOPMENT_LOG.md)

---

## Development Phases

| Phase | Description | Status |
|---|---|---|
| 1 | Project setup & health endpoint | ✅ Complete |
| 2 | Backend foundation (schemas, detection, registry) | ✅ Complete |
| 3 | Static analysis (Ruff, clang-tidy, PMD, ESLint) | ✅ Complete |
| 4 | AI integration (Gemini) | ✅ Complete |
| 5 | Review orchestration & persistence | ✅ Complete |
| 6 | Frontend (Monaco editor, review UI) | ✅ Complete |
| 7 | Integration, benchmarks, quality | ✅ Complete |
