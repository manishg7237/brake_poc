"""Optional cross-encoder reranker (disabled by default). Never required for the application to work."""
from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger(__name__)


class Reranker:
    def __init__(self, enabled: bool, model: str):
        self.enabled, self.model_name, self.model, self.error = enabled, model, None, None
        if enabled:
            try:
                from sentence_transformers import CrossEncoder
                self.model = CrossEncoder(model)
            except Exception as e:  # noqa: BLE001
                self.error = f"{type(e).__name__}: {str(e)[:160]}"
                log.warning("Reranker disabled: %s", self.error)

    @property
    def active(self) -> bool:
        return self.model is not None

    def rerank(self, query: str, hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not self.active or not hits:
            return hits
        scores = self.model.predict([(query, h["chunk"]["text"]) for h in hits])
        for h, s in zip(hits, scores):
            h["rerank_score"] = float(s)
        return sorted(hits, key=lambda h: -h["rerank_score"])
