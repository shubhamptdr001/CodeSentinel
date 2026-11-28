# CodeSentinel

**Multi-Language Autonomous Code Review Agent**

An AI-powered web application that performs static analysis and AI-driven logical review of source code in Python, C++, Java, and JavaScript.

---

## Quick Start

### Prerequisites

- Python 3.13+
- Node.js 22+ and pnpm
- Google Gemini API key (for AI review)

### Backend

```bash
cd backend
python -m venv venv
# Windows
venv\Scripts\activate
# macOS/Linux
source venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
# Edit .env and set GEMINI_API_KEY

uvicorn app.main:app --reload
```

Backend available at: http://127.0.0.1:8000

Health check: http://127.0.0.1:8000/api/v1/health

### Frontend

```bash
cd frontend
pnpm install
pnpm dev
```

Frontend available at: http://localhost:5173

---

## Project Structure

```
CodeSentinel/
├── backend/        # FastAPI backend
├── frontend/       # React + Vite frontend
└── docs/           # Architecture, API, testing, and development log
```

See `docs/` for detailed architecture and API documentation.

---

## Development Phases

| Phase | Description | Status |
|-------|-------------|--------|
| 1 | Project setup & health endpoint | ✅ Complete |
| 2 | Backend foundation (schemas, detection, registry) | ✅ Complete |
| 3 | Static analysis (Ruff, clang-tidy, PMD, ESLint) | ✅ Complete |
| 4 | AI integration (Gemini) | ✅ Complete |
| 5 | Review orchestration & persistence | ✅ Complete |
| 6 | Frontend (Monaco editor, review UI) | ✅ Complete |
| 7 | Integration, benchmarks, quality | ✅ Complete |
