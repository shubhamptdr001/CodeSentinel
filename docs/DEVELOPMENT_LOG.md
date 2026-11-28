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

*(Updated after tests run)*
