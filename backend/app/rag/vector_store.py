"""ChromaDB vector store adapter with review/commit/model/chunker versioning."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import chromadb

from app.core.config import settings


class ChromaVectorStore:
    """VectorStore implementation backed by ChromaDB."""

    def __init__(
        self,
        persist_dir: Optional[str] = None,
        *,
        ephemeral: bool = False,
        collection_name: str = "codesentinel_chunks",
    ) -> None:
        if ephemeral:
            self._client = chromadb.EphemeralClient()
        else:
            target = Path(persist_dir or settings.chroma_persist_dir)
            target.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(path=str(target))
        self._collection_name = collection_name
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def upsert_chunks(
        self,
        review_id: str,
        ids: list[str],
        texts: list[str],
        embeddings: list[list[float]],
        metadatas: list[dict[str, Any]],
    ) -> None:
        if not ids:
            return
        enriched = [{**m, "review_id": review_id} for m in metadatas]
        try:
            self._collection.upsert(
                ids=ids,
                documents=texts,
                embeddings=embeddings,  # type: ignore[arg-type]
                metadatas=enriched,  # type: ignore[arg-type]
            )
        except Exception as exc:  # noqa: BLE001
            if "dimension" not in str(exc).lower():
                raise
            # Recreate collection if embedding model dimension changed (e.g. 128 -> 3072)
            self._client.delete_collection(name=self._collection_name)
            self._collection = self._client.get_or_create_collection(
                name=self._collection_name,
                metadata={"hnsw:space": "cosine"},
            )
            self._collection.upsert(
                ids=ids,
                documents=texts,
                embeddings=embeddings,  # type: ignore[arg-type]
                metadatas=enriched,  # type: ignore[arg-type]
            )

    def needs_reindex(
        self,
        review_id: str,
        commit_sha: str,
        embedding_model: str,
        chunker_version: str,
    ) -> bool:
        """Return True if review chunks are absent or built with a stale SHA/model/chunker."""
        existing = self._collection.get(
            where={"review_id": review_id},
            limit=1,
            include=["metadatas"],
        )
        metas = existing.get("metadatas") or []
        if not metas:
            return True
        first = metas[0]
        return (
            first.get("commit_sha") != commit_sha
            or first.get("embedding_model") != embedding_model
            or first.get("chunker_version") != chunker_version
        )

    def query(
        self,
        review_id: str,
        query_embedding: list[float],
        top_k: int = 10,
        where: Optional[dict[str, Any]] = None,
    ) -> list[dict[str, Any]]:
        filter_clause: dict[str, Any] = {"review_id": review_id}
        if where:
            filter_clause = {"$and": [{"review_id": review_id}, where]}

        res = self._collection.query(
            query_embeddings=[query_embedding],  # type: ignore[arg-type]
            n_results=top_k,
            where=filter_clause,
            include=["documents", "metadatas", "distances"],
        )
        ids_list = (res.get("ids") or [[]])[0]
        docs_list = (res.get("documents") or [[]])[0]
        metas_list = (res.get("metadatas") or [[]])[0]
        dists_list = (res.get("distances") or [[]])[0]

        results: list[dict[str, Any]] = []
        for cid, doc, meta, dist in zip(ids_list, docs_list, metas_list, dists_list):
            similarity = max(0.0, 1.0 - float(dist))
            results.append(
                {
                    "chunk_id": cid,
                    "text": doc,
                    "metadata": dict(meta),
                    "score": similarity,
                }
            )
        return results

    def delete_review(self, review_id: str) -> None:
        self._collection.delete(where={"review_id": review_id})
