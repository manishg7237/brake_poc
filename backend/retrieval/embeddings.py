"""Embedding providers.

Default: Hugging Face Sentence Transformers (local, downloaded once and cached).
Fallback (only if the model cannot be loaded AND EMBEDDING_ALLOW_FALLBACK=true): TF-IDF + SVD vectors, so the
application still runs offline. The backend that was actually used is stored with the index and shown in System Status.
"""
from __future__ import annotations

import logging
import pickle
from pathlib import Path
from typing import Protocol

import numpy as np

log = logging.getLogger(__name__)
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class Embedder(Protocol):
    backend: str
    model: str
    def encode_docs(self, texts: list[str]) -> np.ndarray: ...
    def encode_query(self, text: str) -> np.ndarray: ...


def _normalize(m: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(m, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return (m / n).astype("float32")


class SentenceTransformerEmbedder:
    backend = "sentence_transformers"

    def __init__(self, model: str):
        from sentence_transformers import SentenceTransformer  # imported lazily: heavy dependency
        self.model = model
        self._m = SentenceTransformer(model)

    def encode_docs(self, texts: list[str]) -> np.ndarray:
        return _normalize(np.asarray(self._m.encode(texts, batch_size=32, show_progress_bar=False)))

    def encode_query(self, text: str) -> np.ndarray:
        prefix = BGE_QUERY_PREFIX if "bge" in self.model.lower() and "m3" not in self.model.lower() else ""
        return _normalize(np.asarray(self._m.encode([prefix + text], show_progress_bar=False)))


class TfidfEmbedder:
    backend = "tfidf"
    model = "tfidf-char-ngrams+svd"

    def __init__(self, vectorizer=None, svd=None):
        self.vectorizer, self.svd = vectorizer, svd

    def fit(self, texts: list[str]) -> "TfidfEmbedder":
        from sklearn.decomposition import TruncatedSVD
        from sklearn.feature_extraction.text import TfidfVectorizer
        self.vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, lowercase=True, min_df=1)
        x = self.vectorizer.fit_transform(texts)
        n = max(2, min(192, x.shape[0] - 1, x.shape[1] - 1))
        self.svd = TruncatedSVD(n_components=n, random_state=7).fit(x)
        return self

    def _t(self, texts: list[str]) -> np.ndarray:
        return _normalize(self.svd.transform(self.vectorizer.transform(texts)))

    def encode_docs(self, texts: list[str]) -> np.ndarray: return self._t(texts)
    def encode_query(self, text: str) -> np.ndarray: return self._t([text])

    def save(self, path: Path) -> None:
        with open(path, "wb") as f:
            pickle.dump((self.vectorizer, self.svd), f)

    @classmethod
    def load(cls, path: Path) -> "TfidfEmbedder":
        with open(path, "rb") as f:
            v, s = pickle.load(f)
        return cls(v, s)


def build_embedder(provider: str, model: str, allow_fallback: bool, fit_texts: list[str]) -> tuple[Embedder, str | None]:
    """Returns (embedder, fallback_reason)."""
    if provider == "sentence_transformers":
        try:
            return SentenceTransformerEmbedder(model), None
        except Exception as e:  # noqa: BLE001 - any load/import/download failure
            if not allow_fallback:
                raise RuntimeError(f"Sentence-Transformers model '{model}' could not be loaded: {e}") from e
            log.warning("Sentence-Transformers unavailable (%s). Falling back to TF-IDF vectors.", e)
            return TfidfEmbedder().fit(fit_texts), f"{type(e).__name__}: {str(e)[:160]}"
    return TfidfEmbedder().fit(fit_texts), None


def load_embedder(backend: str, model: str, index_dir: Path) -> Embedder:
    if backend == "sentence_transformers":
        return SentenceTransformerEmbedder(model)
    return TfidfEmbedder.load(index_dir / "tfidf.pkl")
