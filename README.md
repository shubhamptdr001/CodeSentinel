# CodeSentinel

**Multi-Language Autonomous Code Review Agent**

---

## What Is CodeSentinel?

CodeSentinel is an AI-powered code review web application that analyzes source code across **Python**, **C++**, **Java**, and **JavaScript**. It combines deterministic static-analysis linters with structured **Google Gemini** review to surface bugs, security vulnerabilities, performance issues, and maintainability improvements in a clean, developer-focused dashboard.

---

## What It Does & How It Works

### What It Does
- Accepts pasted source code via an interactive **Monaco Editor**.
- Supports **manual language selection**, **filename extension hints**, and **automatic syntax-based language detection** (with mismatch validation when a selected language conflicts with the submitted code).
- Runs **language-specific static analysis** alongside **AI-powered logical & security review**.
- Returns a **standardized review report** with severity statistics (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`, `INFO`), categorized findings (`BUG`, `SECURITY`, `PERFORMANCE`, `QUALITY`, `MAINTAINABILITY`), exact source line references, actionable suggestions, and optional replacement code snippets.
- Persists past reviews in **SQLite** so you can revisit review history at any time.

### How It Works
1. **Detection & Validation:** Validates input size (`MAX_SOURCE_BYTES`) and resolves the language via explicit selection, filename extension, or syntax heuristics. If an explicit selection strongly conflicts with the submitted code, it returns a clear error instead of running the wrong analyzer.
2. **Static Analysis:** Dispatches the code to the language's registered `BaseAnalyzer` implementation (`Ruff` for Python, `Clang-Tidy` for C++, `PMD` for Java, `ESLint` for JavaScript) inside an isolated temporary directory with `shell=False` and strict timeouts—never executing submitted code.
3. **AI Review:** Sends line-numbered source code (framed as untrusted data) to **Google Gemini** (`gemini-3.5-flash-lite` by default) with low-variance generation settings (`temperature=0.1`) and validates the structured JSON response with **Pydantic**.
4. **Validation & Deduplication:** Clamps line references against the actual source line count and merges overlapping static and AI findings while preserving evidence from both sources.
5. **Persistence & Display:** Saves the review to SQLite via SQLAlchemy and renders the summary, severity breakdown, and clickable line-jump cards in the React UI.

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
   ├──► Analyzer Registry ──► Ruff (Python) / Clang-Tidy (C++) / PMD (Java) / ESLint (JS)
   └──► AI Provider       ──► Gemini Provider (Structured JSON + Pydantic Validation)
        │
        ▼
Finding Validator ──► Deduplicator ──► Severity Statistics
        │
        ▼
SQLAlchemy / SQLite Persistence ──► Standardized JSON Response
```

---

## Tech Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, Monaco Editor, Axios, Lucide React |
| **Backend** | Python 3.13, FastAPI, Pydantic v2, SQLAlchemy, SQLite |
| **Static Analysis** | Ruff (Python), Clang-Tidy (C++), PMD (Java), ESLint (JavaScript) |
| **AI** | Google Gemini API (`google-genai` SDK) |
| **Testing** | Pytest, Vitest, React Testing Library |

---

## Setup

### Prerequisites
- **Python** 3.13+
- **Node.js** 22+ and **pnpm**
- **Google Gemini API Key**
- Optional CLI tools on `PATH` for full local static analysis: `clang-tidy` (C++), `pmd` (Java). `ruff` is installed in the backend virtual environment and `eslint` is included via frontend dependencies.

### 1. Clone the Repository

```bash
git clone https://github.com/shubhamptdr001/CodeSentinel.git
cd CodeSentinel
```

### 2. Backend Setup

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

Open `backend/.env` and add your Gemini API key:

```env
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
```

Start the backend:

```powershell
uvicorn app.main:app --reload
```

- Backend API: `http://127.0.0.1:8000`
- Health Check: `http://127.0.0.1:8000/api/v1/health`
- API Docs: `http://127.0.0.1:8000/api/docs`

### 3. Frontend Setup

In a separate terminal:

```powershell
cd frontend
pnpm install
pnpm dev
```

- Web App: `http://localhost:5173`

---

## Folder Structure

```text
CodeSentinel/
├── backend/
│   ├── app/
│   │   ├── ai/              # BaseAIProvider, GeminiAIProvider, review prompts
│   │   ├── analyzers/       # BaseAnalyzer, registry, Python/C++/Java/JS analyzers
│   │   ├── api/routes/      # Health and review REST endpoints
│   │   ├── core/            # Environment configuration (pydantic-settings)
│   │   ├── db/              # SQLAlchemy engine, session, declarative Base
│   │   ├── detection/       # Extension & syntax-based language detector
│   │   ├── models/          # SQLAlchemy ORM models
│   │   ├── review/          # Orchestrator, finding validator, deduplicator
│   │   ├── schemas/         # Pydantic request/response/finding schemas
│   │   └── services/        # Review service & SQLite persistence
│   ├── tests/               # Unit, integration, E2E, and benchmark tests
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/      # Header, Monaco CodeEditorPanel, ReviewResultsPanel, FindingCard, HistoryDrawer
│   │   ├── services/        # Axios API client
│   │   ├── types/           # TypeScript interfaces
│   │   └── test/            # Vitest + React Testing Library tests
│   ├── package.json
│   └── vite.config.ts
└── docs/                    # Architecture, API contract, testing strategy
```

---

## Author & Links

- **Author:** Shubham Patidar (`shubhamptdr001`)
- **GitHub Profile:** [github.com/shubhamptdr001](https://github.com/shubhamptdr001)
- **Repository:** [github.com/shubhamptdr001/CodeSentinel](https://github.com/shubhamptdr001/CodeSentinel)
- **Email:** [sp26619atidarnimcet@gmail.com](mailto:sp26619atidarnimcet@gmail.com)
