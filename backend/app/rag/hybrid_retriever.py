"""Hybrid RAG retriever combining vector, lexical FTS5, symbol lookup, and graph expansion."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from app.core.interfaces import EmbeddingProvider, VectorStore
from app.graph.relationship_graph import CodeGraph
from app.rag.chunker import CodeChunk
from app.rag.lexical_store import SQLiteLexicalStore


@dataclass
class RetrievedChunk:
    chunk_id: str
    file_path: str
    start_line: int
    end_line: int
    symbol: Optional[str]
    chunk_kind: str
    text: str
    score: float
    sources: list[str] = field(default_factory=list)
    relation: str = "semantic"


class HybridRetriever:
    """Combines vector similarity, SQLite FTS5 lexical search, and CodeGraph expansion."""

    def __init__(
        self,
        *,
        embedding_provider: EmbeddingProvider,
        vector_store: VectorStore,
        lexical_store: SQLiteLexicalStore,
        code_graph: Optional[CodeGraph] = None,
        chunks_by_file: Optional[dict[str, list[CodeChunk]]] = None,
    ) -> None:
        self._embedder = embedding_provider
        self._vector_store = vector_store
        self._lexical_store = lexical_store
        self._graph = code_graph
        self._chunks_by_file = chunks_by_file or {}

    def retrieve(
        self,
        review_id: str,
        query: str,
        *,
        seed_file: Optional[str] = None,
        seed_symbols: Optional[list[str]] = None,
        top_k: int = 8,
    ) -> list[RetrievedChunk]:
        merged: dict[tuple[str, int, int], RetrievedChunk] = {}

        def _add(item: RetrievedChunk, source: str, weight: float) -> None:
            key = (item.file_path, item.start_line, item.end_line)
            if key in merged:
                existing = merged[key]
                existing.score += weight
                if source not in existing.sources:
                    existing.sources.append(source)
                if existing.relation == "semantic" and item.relation != "semantic":
                    existing.relation = item.relation
            else:
                item.score = weight
                item.sources = [source]
                merged[key] = item

        # 1. Vector similarity search
        try:
            q_emb = self._embedder.embed_texts([query])[0]
            vector_hits = self._vector_store.query(review_id, q_emb, top_k=top_k)
        except Exception:  # noqa: BLE001
            vector_hits = []
        for hit in vector_hits:
            meta = hit["metadata"]
            _add(
                RetrievedChunk(
                    chunk_id=hit["chunk_id"],
                    file_path=str(meta.get("file_path", "")),
                    start_line=int(meta.get("start_line", 1)),
                    end_line=int(meta.get("end_line", 1)),
                    symbol=meta.get("symbol") or None,
                    chunk_kind=str(meta.get("chunk_kind", "module")),
                    text=hit["text"],
                    score=0.0,
                    relation="semantic",
                ),
                "vector",
                0.5 + 0.5 * float(hit["score"]),
            )

        # 2. Lexical FTS5 search
        for hit in self._lexical_store.search(review_id, query, top_k=top_k):
            meta = hit["metadata"]
            _add(
                RetrievedChunk(
                    chunk_id=hit["chunk_id"],
                    file_path=str(meta.get("file_path", "")),
                    start_line=int(meta.get("start_line", 1)),
                    end_line=int(meta.get("end_line", 1)),
                    symbol=meta.get("symbol") or None,
                    chunk_kind=str(meta.get("chunk_kind", "module")),
                    text=hit["text"],
                    score=0.0,
                    relation="lexical",
                ),
                "lexical",
                0.6 + 0.4 * float(hit["score"]),
            )

        # 3. Symbol lookup + Graph expansion
        if self._graph is not None:
            for sym_name in seed_symbols or []:
                for sym in self._graph.get_definition(sym_name):
                    for c in self._chunks_by_file.get(sym.file_path, []):
                        if c.symbol == sym.name or (c.start_line <= sym.start_line <= c.end_line):
                            _add(
                                RetrievedChunk(
                                    chunk_id=c.chunk_id,
                                    file_path=c.file_path,
                                    start_line=c.start_line,
                                    end_line=c.end_line,
                                    symbol=c.symbol,
                                    chunk_kind=c.chunk_kind,
                                    text=c.text,
                                    score=0.0,
                                    relation="definition",
                                ),
                                "symbol_graph",
                                1.2,
                            )

            if seed_file:
                for rel_file in self._graph.get_related_files(seed_file, max_hops=1):
                    for c in self._chunks_by_file.get(rel_file, [])[:2]:
                        _add(
                            RetrievedChunk(
                                chunk_id=c.chunk_id,
                                file_path=c.file_path,
                                start_line=c.start_line,
                                end_line=c.end_line,
                                symbol=c.symbol,
                                chunk_kind=c.chunk_kind,
                                text=c.text,
                                score=0.0,
                                relation="graph_neighbor",
                            ),
                            "symbol_graph",
                            0.85,
                        )

        ranked = sorted(merged.values(), key=lambda x: (-x.score, x.file_path, x.start_line))
        return ranked[:top_k]
