"""SQLite FTS5 lexical/identifier search index for exact code terms and paths."""
from __future__ import annotations

import re
import sqlite3
from typing import Any

from app.rag.chunker import CodeChunk

_SAFE_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+")


class SQLiteLexicalStore:
    """Exact lexical/identifier search backed by SQLite FTS5."""

    def __init__(self, db_path: str = ":memory:") -> None:
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS chunks_meta (
                chunk_id TEXT PRIMARY KEY,
                review_id TEXT NOT NULL,
                commit_sha TEXT NOT NULL,
                file_path TEXT NOT NULL,
                language TEXT NOT NULL,
                start_line INTEGER NOT NULL,
                end_line INTEGER NOT NULL,
                symbol TEXT,
                chunk_kind TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                text TEXT NOT NULL
            );
            CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                chunk_id UNINDEXED,
                review_id UNINDEXED,
                file_path,
                symbol,
                text
            );
            """
        )
        self._conn.commit()

    def index_chunks(self, chunks: list[CodeChunk]) -> None:
        if not chunks:
            return
        with self._conn:
            for c in chunks:
                self._conn.execute(
                    """
                    INSERT OR REPLACE INTO chunks_meta
                    (chunk_id, review_id, commit_sha, file_path, language, start_line, end_line, symbol, chunk_kind, content_hash, text)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        c.chunk_id,
                        c.review_id,
                        c.commit_sha,
                        c.file_path,
                        c.language,
                        c.start_line,
                        c.end_line,
                        c.symbol,
                        c.chunk_kind,
                        c.content_hash,
                        c.text,
                    ),
                )
                self._conn.execute(
                    "DELETE FROM chunks_fts WHERE chunk_id = ?",
                    (c.chunk_id,),
                )
                self._conn.execute(
                    "INSERT INTO chunks_fts (chunk_id, review_id, file_path, symbol, text) VALUES (?, ?, ?, ?, ?)",
                    (c.chunk_id, c.review_id, c.file_path, c.symbol or "", c.text),
                )

    def search(self, review_id: str, query: str, top_k: int = 10) -> list[dict[str, Any]]:
        tokens = _SAFE_TOKEN_RE.findall(query)
        if not tokens:
            return []
        fts_query = " OR ".join(f'"{tok}"' for tok in tokens[:12])
        rows = self._conn.execute(
            """
            SELECT m.*, bm25(chunks_fts) AS rank
            FROM chunks_fts
            JOIN chunks_meta m ON m.chunk_id = chunks_fts.chunk_id
            WHERE chunks_fts MATCH ? AND m.review_id = ?
            ORDER BY rank
            LIMIT ?
            """,
            (fts_query, review_id, top_k),
        ).fetchall()

        results: list[dict[str, Any]] = []
        for idx, row in enumerate(rows):
            score = 1.0 / (1.0 + idx)
            results.append(
                {
                    "chunk_id": row["chunk_id"],
                    "text": row["text"],
                    "score": score,
                    "metadata": {
                        "review_id": row["review_id"],
                        "commit_sha": row["commit_sha"],
                        "file_path": row["file_path"],
                        "language": row["language"],
                        "start_line": row["start_line"],
                        "end_line": row["end_line"],
                        "symbol": row["symbol"] or "",
                        "chunk_kind": row["chunk_kind"],
                    },
                }
            )
        return results

    def delete_review(self, review_id: str) -> None:
        with self._conn:
            self._conn.execute("DELETE FROM chunks_fts WHERE review_id = ?", (review_id,))
            self._conn.execute("DELETE FROM chunks_meta WHERE review_id = ?", (review_id,))

    def close(self) -> None:
        self._conn.close()
