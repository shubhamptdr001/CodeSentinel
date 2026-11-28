# Known Limitations — CodeSentinel

- **Phase 0 Baseline:** Repository ingestion, Tree-sitter parsing, ChromaDB hybrid RAG, static analyzer adapters, autonomous investigation, and SSE streaming are not yet implemented (scheduled for Phases 1–6).
- **Public GitHub Only:** Private repositories and non-GitHub hosts are out of scope and will be rejected.
- **No Code Execution:** Repository code, build scripts, package scripts, tests, and suggested fixes are never executed.
- **External Analyzers:** Static analyzers (`ruff`, `eslint`, `clang-tidy`, `pmd`, etc.) depend on local tool availability when wired in Phase 4.
