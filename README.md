# CodeSentinel

**Autonomous Public GitHub Repository Code Review Agent**

CodeSentinel is an evidence-first, repository-scale code review system that ingests a public GitHub repository URL, pins an immutable commit snapshot, constructs a cross-file symbol graph and hybrid RAG index, runs non-executing static analysis alongside bounded Gemini structured reasoning, verifies every finding and suggested patch against actual source files, and streams live progress and findings to a React + Monaco UI over Server-Sent Events (SSE).

---

## Key Capabilities

- **Public GitHub Snapshot Pinning & SSRF Defense**
  - Strictly accepts canonical `https://github.com/<owner>/<repo>` URLs and rejects private/loopback IPs, custom ports, embedded credentials, non-HTTPS schemes, and path traversal.
  - Resolves the default branch and immutable commit SHA, then performs an isolated shallow checkout (`core.hooksPath=devnull`, `protocol.file.allow=never`, `submodule.recurse=false`, `shell=False`) with guaranteed temporary workspace cleanup.
  - **Zero Repository Code Execution:** Never executes submitted repository code, build scripts, package managers, or test suites.
- **Multi-Language Parsing & Cross-File Symbol Graph**
  - Parses source files via Tree-sitter (`tree-sitter-language-pack`), Python AST, and lexical fallback into 1-based symbol spans, imports, call sites, and inheritance relationships (`IMPORTS`, `CALLS`, `INHERITS`, `TESTS`).
- **Secret-Redacted Hybrid RAG**
  - Masks API keys, tokens, private keys, and credential literals (`secret_redactor.py`) before chunking, embedding, indexing, or prompting.
  - Combines **ChromaDB** vector similarity (with automatic batching and dimension-safe collection isolation), **SQLite FTS5** exact identifier search, and **CodeGraph** 1-hop cross-file expansion.
- **Static Analysis & Bounded Autonomous Investigation**
  - Runs trusted built-in static analyzers across Python (`python_ast_rules`, `ruff`), JavaScript/TypeScript (`js_ts_security_rules`), and Java/C/C++/Go/Rust (`multilang_security_rules`) with fixed flags, timeouts, and output caps.
  - Prioritizes high-risk and high-centrality files, wraps all repository code in `<untrusted_repository_code>` prompt-injection delimiters, and enforces strict JSON schema validation, `preconditions`, `counter_evidence`, and hard task/call/token/wall-time budgets.
- **Evidence Verification & Disposable Patch Validation**
  - Rejects findings with fabricated paths, out-of-range line spans, or source-mismatched excerpts; deduplicates overlapping static + AI findings into `HYBRID` findings.
  - Validates suggested unified diffs on a **disposable temporary copy** (including Python AST syntax verification), never mutating the original checkout or GitHub.
- **Live SSE Streaming & Monaco Source Navigation**
  - Streams `review.stage`, `review.metadata`, `review.coverage`, `review.finding`, `review.warning`, and terminal events (`review.completed`, `review.failed`, `review.cancelled`) with SQLite persistence and `Last-Event-ID` replay.
  - React + Tailwind + Monaco Editor UI with severity/language filters, finding detail view, coverage/limitations disclosure, and exact line-range navigation.

---

## Architecture

```mermaid
flowchart LR
    UI["React + Monaco UI (SSE)"] -->|POST /api/reviews| API["FastAPI Backend"]
    API --> GH["GitHub Provider (Pinned Commit Checkout)"]
    GH --> INV["Inventory & Coverage Tiers"]
    INV --> PARSE["Tree-sitter / AST Parser & CodeGraph"]
    PARSE --> RAG["Hybrid RAG (ChromaDB + SQLite FTS5)"]
    INV --> SA["Static Analyzers (AST / Ruff)"]
    RAG --> AI["Bounded Gemini Investigator"]
    SA --> VAL["Evidence & Disposable Patch Validator"]
    AI --> VAL
    VAL --> DB["SQLite Persistence & EventBus"]
    DB -->|GET /api/reviews/:id/events| UI
```

---

## Language Support Disclosure

| Tier | Languages | Capabilities |
| :--- | :--- | :--- |
| **Deep** | Python, JavaScript, TypeScript, Java, C++, C | Semantic symbol/import/call parsing, cross-file graph edges, semantic chunking, hybrid RAG, and built-in static security/reliability analyzers (`python_ast_rules`, `ruff`, `js_ts_security_rules`, `multilang_security_rules`). |
| **Partial** | Go, Rust, C#, Ruby, PHP, Kotlin, Swift | Tree-sitter / lexical symbol extraction, cross-file import/call heuristics, hybrid RAG, multi-language static security rules (Go/Rust), and AI investigation. |
| **Inventory Only** | JSON, YAML, TOML, Markdown, HTML, CSS, SQL, Shell, Dockerfile | Inventoried for repository coverage reporting and context; not deeply parsed for symbol graphs. |

---

## API & SSE Contract

| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/api/health` | `GET` | Service health and Python runtime check |
| `/api/reviews` | `POST` | Submit `{ "repository_url": "https://github.com/owner/repo" }` (`202 Accepted`) |
| `/api/reviews/{review_id}` | `GET` | Current review status, commit metadata, coverage, and warnings |
| `/api/reviews/{review_id}/events` | `GET` | SSE stream (`review.stage`, `review.metadata`, `review.coverage`, `review.finding`, `review.warning`, terminal states) |
| `/api/reviews/{review_id}/findings` | `GET` | Verified findings (supports `?severity=` and `?language=` filters) |
| `/api/reviews/{review_id}/files` | `GET` | Indexed repository file inventory |
| `/api/reviews/{review_id}/files/content` | `GET` | Safe redacted file content (`?path=<relative_path>`) |
| `/api/reviews/{review_id}/cancel` | `POST` | Request cooperative cancellation |

---

## Local Setup

### Prerequisites
- Python 3.11+ (tested on Python 3.13)
- Node.js 18+ and npm
- `git` CLI installed on `PATH`
- Optional: a Google Gemini API key (`GEMINI_API_KEY`) for AI investigation and Gemini embeddings

### 1. Backend
```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env to set GEMINI_API_KEY (optional; without it, static analysis still runs and reviews complete as partial)
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. Frontend
```powershell
cd frontend
npm install
npm run dev
```
Open **`http://localhost:5173`** in your browser.

---

## Verification & Quality Gates

All checks pass locally:
- **Backend Lint:** `.\venv\Scripts\ruff.exe check app tests` — 0 errors
- **Backend Typecheck:** `.\venv\Scripts\mypy.exe app --ignore-missing-imports` — 0 errors across 52 source files
- **Backend Tests:** `.\venv\Scripts\pytest.exe -v` — 61 passed (security controls, URL/SSRF validation, snapshot isolation, inventory caps, parsing/graph, hybrid RAG & secret redaction, static analyzers, LLM schema/budgets, evidence & disposable patch validation, API/SSE/cancel, and evaluation suite)
- **Frontend Lint, Build & Tests:** `npm run lint`, `npm run build`, `npm run test:run` — all passed

---

## Known Limitations

- **No perfect detection guarantee:** Static rules and LLM reasoning can miss runtime or domain-specific defects and are bounded by retrieved context and configured call/token budgets.
- **Public GitHub repositories only:** Private repositories, SSH URLs, and non-GitHub hosts are rejected by design.
- **No code execution:** Submitted repository code, build scripts, and tests are never executed.
- **Language-specific static analyzers:** Built-in static analyzers cover Python (`python_ast_rules`, `ruff`), JavaScript/TypeScript (`js_ts_security_rules`), and Java/C/C++/Go/Rust (`multilang_security_rules`); other partial/inventory-only languages rely on Tree-sitter/graph analysis and AI investigation.

See [docs/ACCEPTANCE_CHECKLIST.md](docs/ACCEPTANCE_CHECKLIST.md), [docs/SECURITY.md](docs/SECURITY.md), and [docs/DEVELOPMENT_LOG.md](docs/DEVELOPMENT_LOG.md) for full details.
