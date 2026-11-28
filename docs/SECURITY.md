# Security Architecture — CodeSentinel

## 1. Threat Model & Non-Negotiable Boundaries

CodeSentinel accepts arbitrary untrusted source code from users and sends it to local static analysis tools and the Google Gemini API. The primary risks are:
- **Arbitrary code execution** on the host via user-submitted code or AI-suggested patches.
- **Command / config injection** when invoking external static analysis CLIs.
- **Prompt injection** hidden inside source comments, docstrings, or string literals.
- **Credential exposure** of `GEMINI_API_KEY` to the browser, git history, logs, or SQLite.
- **Resource exhaustion** from oversized payloads, runaway subprocesses, or unbounded output.

## 2. Zero-Execution Policy

- Submitted source code is **never** executed, imported, compiled into runnable binaries, or passed to `eval()` / `exec()`.
- AI-generated `suggested_code` is treated as untrusted text and labeled **`Proposed Patch (Not Auto-Applied)`** in the UI; it is never executed or written back to disk.
- Automated AST checks in `backend/tests/test_security_controls.py` enforce zero `shell=True`, `eval()`, or `exec()` calls inside `backend/app/`.

## 3. Subprocess Controls

All static analyzers inherit `BaseAnalyzer` (`backend/app/analyzers/base.py`), which enforces:
- `shell=False` with fixed, allowlisted argument lists.
- Isolated `tempfile.TemporaryDirectory(prefix="codesentinel_")` per run with automatic cleanup.
- Isolated tool configurations so submitted code or parent directories cannot alter analyzer behavior:
  - Ruff: `--isolated --no-cache`
  - ESLint: `--no-inline-config --config <tmp>/eslint.config.mjs`
  - Clang-Tidy: `--config={}`
  - PMD: `--no-cache`
- Bounded execution via `ANALYZER_TIMEOUT_SECONDS` (default `30s`) and `MAX_ANALYZER_OUTPUT_BYTES` (default `1 MiB`).

## 4. Secrets & CORS

- `GEMINI_API_KEY` is read exclusively by the backend via `pydantic-settings` from `backend/.env` (excluded from git via `.gitignore` and `backend/.gitignore`).
- `frontend/src/` contains zero references to `GEMINI_API_KEY` or `VITE_GEMINI` (verified by `test_security_controls.py`).
- Exception messages and logs never include the API key value.
- CORS (`backend/app/main.py`) restricts origins to `FRONTEND_ORIGIN` (no wildcard `*`).

## 5. Prompt Injection & AI Output Validation

- `SYSTEM_INSTRUCTION` (`backend/app/ai/prompts/review_prompt.py`) instructs Gemini to treat all submitted code, comments, and strings as **untrusted data** inside `--- BEGIN UNTRUSTED SOURCE --- ... --- END UNTRUSTED SOURCE ---`.
- Gemini responses must pass strict Pydantic validation (`_AIRawResponse`), with `max_output_tokens=4096` and at most one bounded JSON repair attempt.
- `finding_validator.py` verifies line ranges (`1..N`) and `evidence_excerpt` presence (`±2` lines), marking mismatched or out-of-range AI findings as `unverified`.

## 6. Data Retention & Privacy

- Persisted reviews are stored in local SQLite (`reviews` table) with UTC timestamps.
- `source_code` is stored in `reviews.source_code` for auditability and is omitted from `GET /api/v1/reviews` list summaries.
- API keys are never persisted in SQLite.
