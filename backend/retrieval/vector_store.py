"""FAISS vector index (inner product on L2-normalised vectors == cosine). Falls back to NumPy if faiss is missing."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

try:
    import faiss  # type: ignore
except Exception:  # pragma: no cover
    faiss = None


class VectorStore:
    def __init__(self, ids: list[str], vectors: np.ndarray):
        self.ids, self.vectors = ids, vectors.astype("float32")
        self.index = None
        if faiss is not None:
            self.index = faiss.IndexFlatIP(self.vectors.shape[1])
            self.index.add(self.vectors)

    @property
    def engine(self) -> str:
        return "faiss" if self.index is not None else "numpy"

    def search(self, qvec: np.ndarray, k: int) -> list[tuple[str, float]]:
        k = min(k, len(self.ids))
        if self.index is not None:
            sims, idx = self.index.search(qvec.astype("float32"), k)
            return [(self.ids[i], float(s)) for i, s in zip(idx[0], sims[0]) if i >= 0]
        sims = (self.vectors @ qvec.astype("float32").T).ravel()
        order = np.argsort(-sims)[:k]
        return [(self.ids[i], float(sims[i])) for i in order]

    def save(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        np.save(directory / "embeddings.npy", self.vectors)
        (directory / "ids.json").write_text(json.dumps(self.ids))
        if self.index is not None:
            faiss.write_index(self.index, str(directory / "faiss.index"))

    @classmethod
    def load(cls, directory: Path) -> "VectorStore":
        vectors = np.load(directory / "embeddings.npy")
        ids = json.loads((directory / "ids.json").read_text(encoding="utf-8"))
        return cls(ids, vectors)
