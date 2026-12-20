"""Builds all persistent retrieval artefacts: SQLite chunk store + FTS5 index, embeddings, FAISS index."""
from __future__ import annotations

import json
from typing import Any

from ..config import Settings
from ..database.db import Database
from .embeddings import TfidfEmbedder, build_embedder
from .vector_store import VectorStore


def embed_text(ch: dict[str, Any]) -> str:
    return f"{ch.get('subsystem') or ''} | {ch.get('heading') or ''} | {ch['text']}"


def build_indexes(settings: Settings, db: Database, chunks: list[dict[str, Any]]) -> dict[str, Any]:
    searchable = [c for c in chunks if c.get("content_type") != "contents"]
    db.replace_chunks(chunks)
    # FTS5 only over searchable chunks: remove the contents-page chunks from the keyword index
    with db.conn() as c:
        for ch in chunks:
            if ch.get("content_type") == "contents":
                c.execute("DELETE FROM chunks_fts WHERE chunk_id=?", (ch["chunk_id"],))
    texts = [embed_text(c) for c in searchable]
    embedder, fallback_reason = build_embedder(settings.embedding_provider, settings.embedding_model,
                                               settings.embedding_allow_fallback, texts)
    vectors = embedder.encode_docs(texts)
    store = VectorStore([c["chunk_id"] for c in searchable], vectors)
    settings.indexes_dir.mkdir(parents=True, exist_ok=True)
    store.save(settings.indexes_dir)
    if isinstance(embedder, TfidfEmbedder):
        embedder.save(settings.indexes_dir / "tfidf.pkl")
    meta = {"embedding_backend": embedder.backend, "embedding_model": embedder.model, "fallback_reason": fallback_reason,
            "vector_engine": store.engine, "vectors": len(store.ids), "dimension": int(vectors.shape[1]),
            "requested_provider": settings.embedding_provider}
    (settings.indexes_dir / "index_meta.json").write_text(json.dumps(meta, indent=2))
    return meta
