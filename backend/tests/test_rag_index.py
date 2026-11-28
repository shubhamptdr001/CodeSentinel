"""Unit tests for Phase 3: secret redaction, chunking, vector/lexical stores, and hybrid retrieval."""
from __future__ import annotations

from types import SimpleNamespace

from app.graph.relationship_graph import build_code_graph
from app.parsing.registry import ParserRegistry
from app.rag.chunker import CHUNKER_VERSION, chunk_parsed_file
from app.rag.embeddings import DeterministicHashEmbeddingProvider, GeminiEmbeddingProvider
from app.rag.hybrid_retriever import HybridRetriever
from app.rag.lexical_store import SQLiteLexicalStore
from app.rag.secret_redactor import redact_secrets
from app.rag.vector_store import ChromaVectorStore
from app.schemas.review import FileRecord


def _file_record(path: str, language: str, content: str) -> FileRecord:
    return FileRecord(
        relative_path=path,
        language=language,
        size_bytes=len(content.encode("utf-8")),
        coverage_tier="deep",
    )


def test_secret_redactor_masks_common_tokens() -> None:
    raw = (
        'API_KEY = "AIzaSyD123456789012345678901234567890"\n'
        'GITHUB_TOKEN = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"\n'
        'OPENAI_KEY = "sk-proj-abcdefghijklmnopqrstuvwxyz123456"\n'
        'AWS_KEY = "AKIAIOSFODNN7EXAMPLE"\n'
        'db_password = "super_secret_password_123"\n'
        "normal_var = 42\n"
    )
    redacted = redact_secrets(raw)
    assert "AIzaSyD" not in redacted
    assert "ghp_abcdefghijklmnopqrstuvwxyz" not in redacted
    assert "sk-proj-abcdefghijklmnopqrstuvwxyz" not in redacted
    assert "AKIAIOSFODNN7EXAMPLE" not in redacted
    assert "super_secret_password_123" not in redacted
    assert "[REDACTED" in redacted
    assert "normal_var = 42" in redacted


def test_chunk_parsed_file_preserves_metadata_and_redacts() -> None:
    source = (
        "import os\n\n"
        'SECRET_TOKEN = "ghp_1234567890abcdefghijklmnopqrstuvwxyz"\n\n'
        "def authenticate(user: str) -> bool:\n"
        "    if not user:\n"
        "        return False\n"
        "    return True\n"
    )
    registry = ParserRegistry()
    parsed = registry.parse_file(_file_record("src/auth.py", "python", source), source)
    chunks = chunk_parsed_file(
        parsed,
        source,
        review_id="rev-1",
        commit_sha="deadbeef" * 5,
    )

    assert len(chunks) >= 1
    auth_chunks = [c for c in chunks if c.symbol == "authenticate"]
    assert len(auth_chunks) == 1
    c = auth_chunks[0]
    assert c.review_id == "rev-1"
    assert c.commit_sha == "deadbeef" * 5
    assert c.file_path == "src/auth.py"
    assert c.language == "python"
    assert c.start_line >= 1
    assert c.end_line >= c.start_line
    assert len(c.content_hash) == 64
    assert c.chunker_version == CHUNKER_VERSION

    joined = "\n".join(ch.text for ch in chunks)
    assert "ghp_1234567890abcdefghijklmnopqrstuvwxyz" not in joined


def test_sqlite_lexical_store_fts5_exact_identifier_search() -> None:
    source_py = (
        "def verify_token(token: str) -> bool:\n"
        "    return len(token) > 10\n"
    )
    source_cpp = (
        "#include <vector>\n"
        "int sum_items(const std::vector<int>& items) {\n"
        "    return items.size();\n"
        "}\n"
    )
    registry = ParserRegistry()
    parsed_py = registry.parse_file(
        _file_record("src/auth.py", "python", source_py), source_py
    )
    parsed_cpp = registry.parse_file(
        _file_record("src/calc.cpp", "cpp", source_cpp), source_cpp
    )

    chunks = chunk_parsed_file(
        parsed_py, source_py, review_id="rev-fts", commit_sha="abc123"
    ) + chunk_parsed_file(
        parsed_cpp, source_cpp, review_id="rev-fts", commit_sha="abc123"
    )

    store = SQLiteLexicalStore(":memory:")
    try:
        store.index_chunks(chunks)

        hits_py = store.search("rev-fts", "verify_token", top_k=5)
        assert len(hits_py) >= 1
        assert hits_py[0]["metadata"]["file_path"] == "src/auth.py"

        hits_cpp = store.search("rev-fts", "std::vector", top_k=5)
        assert len(hits_cpp) >= 1
        assert hits_cpp[0]["metadata"]["file_path"] == "src/calc.cpp"

        # Review isolation
        assert store.search("other-review", "verify_token", top_k=5) == []

        # Delete review
        store.delete_review("rev-fts")
        assert store.search("rev-fts", "verify_token", top_k=5) == []
    finally:
        store.close()


def test_chroma_vector_store_versioning_and_query() -> None:
    store = ChromaVectorStore(ephemeral=True, collection_name="test_rag_chroma")
    embedder = DeterministicHashEmbeddingProvider(dim=64)

    review_id = "rev-chroma"
    commit_sha = "1111222233334444"
    texts = [
        "def verify_token(token): return check_signature(token)",
        "def render_homepage(): return '<html>hello</html>'",
    ]
    embeddings = embedder.embed_texts(texts)
    metadatas = [
        {
            "file_path": "src/auth.py",
            "start_line": 1,
            "end_line": 1,
            "symbol": "verify_token",
            "chunk_kind": "function",
            "commit_sha": commit_sha,
            "embedding_model": embedder.model_name,
            "chunker_version": CHUNKER_VERSION,
        },
        {
            "file_path": "src/web.py",
            "start_line": 1,
            "end_line": 1,
            "symbol": "render_homepage",
            "chunk_kind": "function",
            "commit_sha": commit_sha,
            "embedding_model": embedder.model_name,
            "chunker_version": CHUNKER_VERSION,
        },
    ]
    store.upsert_chunks(
        review_id,
        ids=["c1", "c2"],
        texts=texts,
        embeddings=embeddings,
        metadatas=metadatas,
    )

    assert not store.needs_reindex(
        review_id, commit_sha, embedder.model_name, CHUNKER_VERSION
    )
    assert store.needs_reindex(
        review_id, "new_sha_999", embedder.model_name, CHUNKER_VERSION
    )
    assert store.needs_reindex(
        review_id, commit_sha, "other-embed-model", CHUNKER_VERSION
    )
    assert store.needs_reindex(
        review_id, commit_sha, embedder.model_name, "v999"
    )

    q_emb = embedder.embed_texts(["verify_token signature"])[0]
    hits = store.query(review_id, q_emb, top_k=2)
    assert len(hits) == 2
    assert hits[0]["metadata"]["file_path"] == "src/auth.py"

    store.delete_review(review_id)
    assert store.needs_reindex(
        review_id, commit_sha, embedder.model_name, CHUNKER_VERSION
    )


def test_hybrid_retriever_cross_file_recall() -> None:
    files = {
        "src/auth.py": (
            "def verify_token(token: str) -> bool:\n"
            "    if token == 'hardcoded-bypass':\n"
            "        return True\n"
            "    return len(token) == 32\n"
        ),
        "src/api.py": (
            "from src.auth import verify_token\n\n"
            "def handle_request(header: str) -> int:\n"
            "    if verify_token(header):\n"
            "        return 200\n"
            "    return 401\n"
        ),
        "tests/test_auth.py": (
            "from src.auth import verify_token\n\n"
            "def test_verify_token_rejects_short():\n"
            "    assert verify_token('short') is False\n"
        ),
    }

    registry = ParserRegistry()
    parsed_files = [
        registry.parse_file(_file_record(path, "python", content), content)
        for path, content in files.items()
    ]
    graph = build_code_graph(parsed_files)

    review_id = "rev-hybrid"
    commit_sha = "cafebabe" * 5
    all_chunks = []
    chunks_by_file = {}
    for pf in parsed_files:
        f_chunks = chunk_parsed_file(
            pf, files[pf.file_path], review_id=review_id, commit_sha=commit_sha
        )
        chunks_by_file[pf.file_path] = f_chunks
        all_chunks.extend(f_chunks)

    embedder = DeterministicHashEmbeddingProvider(dim=128)
    vector_store = ChromaVectorStore(ephemeral=True, collection_name="test_hybrid_rag")
    lexical_store = SQLiteLexicalStore(":memory:")

    try:
        embeddings = embedder.embed_texts([c.text for c in all_chunks])
        vector_store.upsert_chunks(
            review_id,
            ids=[c.chunk_id for c in all_chunks],
            texts=[c.text for c in all_chunks],
            embeddings=embeddings,
            metadatas=[
                {
                    "file_path": c.file_path,
                    "start_line": c.start_line,
                    "end_line": c.end_line,
                    "symbol": c.symbol or "",
                    "chunk_kind": c.chunk_kind,
                    "commit_sha": c.commit_sha,
                    "embedding_model": embedder.model_name,
                    "chunker_version": c.chunker_version,
                }
                for c in all_chunks
            ],
        )
        lexical_store.index_chunks(all_chunks)

        retriever = HybridRetriever(
            embedding_provider=embedder,
            vector_store=vector_store,
            lexical_store=lexical_store,
            code_graph=graph,
            chunks_by_file=chunks_by_file,
        )

        results = retriever.retrieve(
            review_id,
            "verify_token authentication bypass in handle_request",
            seed_file="src/api.py",
            seed_symbols=["verify_token", "handle_request"],
            top_k=8,
        )
        retrieved_files = {r.file_path for r in results}
        assert "src/auth.py" in retrieved_files
        assert "tests/test_auth.py" in retrieved_files
    finally:
        lexical_store.close()


def test_gemini_embedding_provider_batches_requests_to_100(monkeypatch: object) -> None:
    batch_sizes: list[int] = []

    class _FakeModels:
        def embed_content(self, *, model: str, contents: list[str]) -> SimpleNamespace:
            batch_sizes.append(len(contents))
            return SimpleNamespace(
                embeddings=[SimpleNamespace(values=[0.1, 0.2]) for _ in contents]
            )

    class _FakeClient:
        def __init__(self, api_key: str) -> None:
            self.models = _FakeModels()

    import app.rag.embeddings as emb_mod

    monkeypatch.setattr(emb_mod.genai, "Client", _FakeClient)  # type: ignore[attr-defined]
    provider = GeminiEmbeddingProvider(api_key="fake-key", model="text-embedding-004")
    vectors = provider.embed_texts([f"chunk {i}" for i in range(250)])

    assert len(vectors) == 250
    assert batch_sizes == [100, 100, 50]


def test_gemini_embedding_provider_falls_back_on_404(monkeypatch: object) -> None:
    attempted_models: list[str] = []

    class _FakeModels:
        def embed_content(self, *, model: str, contents: list[str]) -> SimpleNamespace:
            attempted_models.append(model)
            if model == "text-embedding-004":
                raise RuntimeError("404 NOT_FOUND: model not found")
            return SimpleNamespace(
                embeddings=[SimpleNamespace(values=[0.5, 0.5]) for _ in contents]
            )

    class _FakeClient:
        def __init__(self, api_key: str) -> None:
            self.models = _FakeModels()

    import app.rag.embeddings as emb_mod

    monkeypatch.setattr(emb_mod.genai, "Client", _FakeClient)  # type: ignore[attr-defined]
    provider = GeminiEmbeddingProvider(api_key="fake-key", model="text-embedding-004")
    vectors = provider.embed_texts(["def hello(): pass"])

    assert attempted_models == ["text-embedding-004", "gemini-embedding-001"]
    assert provider.model_name == "gemini-embedding-001"
    assert vectors == [[0.5, 0.5]]


def test_chroma_vector_store_handles_dimension_change() -> None:
    store = ChromaVectorStore(ephemeral=True, collection_name="test_dim_change")
    store.upsert_chunks(
        "rev-1",
        ids=["c1"],
        texts=["def a(): pass"],
        embeddings=[[0.1, 0.2, 0.3, 0.4]],
        metadatas=[{"file_path": "a.py", "start_line": 1, "end_line": 1}],
    )
    # Now upsert with a different embedding dimension (e.g. 6 instead of 4)
    store.upsert_chunks(
        "rev-2",
        ids=["c2"],
        texts=["def b(): pass"],
        embeddings=[[0.1, 0.2, 0.3, 0.4, 0.5, 0.6]],
        metadatas=[{"file_path": "b.py", "start_line": 1, "end_line": 1}],
    )
    hits = store.query("rev-2", [0.1, 0.2, 0.3, 0.4, 0.5, 0.6], top_k=1)
    assert len(hits) == 1
    assert hits[0]["metadata"]["file_path"] == "b.py"
