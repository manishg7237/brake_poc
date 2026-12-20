"""Shared application state (settings, DB, retrieval stack, LLM, engines)."""
from __future__ import annotations

import json
import logging
import threading
from typing import Any

from fastapi import HTTPException, Request

from ..config import Settings
from ..database.db import Database
from ..engine.recommendation_engine import RecommendationEngine
from ..engine.troubleshooting import TroubleshootingAssistant
from ..llm.answer_generator import AnswerGenerator
from ..llm.client import make_llm
from ..retrieval.embeddings import load_embedder
from ..retrieval.hybrid_search import HybridSearcher
from ..retrieval.reranker import Reranker
from ..retrieval.vector_store import VectorStore

log = logging.getLogger(__name__)


class AppState:
    def __init__(self, settings: Settings):
        self.settings = settings
        settings.ensure_dirs()
        self.db = Database(settings.db_path)
        self.llm = make_llm(settings)
        self.lock = threading.Lock()
        self.searcher: HybridSearcher | None = None
        self.qa: AnswerGenerator | None = None
        self.recs: RecommendationEngine | None = None
        self.trouble: TroubleshootingAssistant | None = None
        self.knowledge: dict[str, Any] = {}
        self.rules: list[dict[str, Any]] = []
        self.index_meta: dict[str, Any] = {}
        self.reranker = Reranker(settings.reranker_enabled, settings.reranker_model)
        self.load()

    @property
    def ready(self) -> bool:
        return self.searcher is not None

    def load(self) -> None:
        s = self.settings
        kp, rp, mp = s.processed_dir / "knowledge.json", s.processed_dir / "maintenance_rules.json", s.indexes_dir / "index_meta.json"
        if not (kp.exists() and rp.exists() and mp.exists() and (s.indexes_dir / "embeddings.npy").exists()):
            self.searcher = self.qa = self.recs = self.trouble = None
            return
        self.knowledge = json.loads(kp.read_text(encoding="utf-8"))
        self.rules = json.loads(rp.read_text(encoding="utf-8"))
        self.index_meta = json.loads(mp.read_text(encoding="utf-8"))
        emb = load_embedder(self.index_meta["embedding_backend"], self.index_meta["embedding_model"], s.indexes_dir)
        self.searcher = HybridSearcher(self.db, emb, VectorStore.load(s.indexes_dir), self.reranker, s.candidates, s.rrf_k)
        self.qa = AnswerGenerator(self.searcher, self.llm, self.rules, s)
        self.recs = RecommendationEngine(self.rules, self.searcher, s.upcoming_days, s.upcoming_km, self.knowledge["facts"])
        self.trouble = TroubleshootingAssistant(self.searcher, self.knowledge["facts"])
        log.info("Knowledge stack loaded (%s, %s vectors)", emb.backend, len(self.searcher.store.ids))


def load_profile(st: "AppState"):
    from ..engine.vehicle_profile import VehicleProfile
    got = st.db.load_profile()
    return VehicleProfile.model_validate(got[0]) if got else None


def require_vehicle(request: Request) -> AppState:
    """Vehicle-first gate: the dashboard endpoints are unavailable until a covered vehicle has been registered."""
    st = get_state(request)
    ctx = st.db.load_context()
    if not ctx or not st.db.load_profile():
        raise HTTPException(status_code=428, detail="Register your vehicle first. The vehicle profile must be established before using the brake dashboard.")
    require_ready(request)
    if not ctx.get("dashboard_enabled"):
        raise HTTPException(status_code=428, detail="The registered vehicle is not covered by the uploaded manual: " + " ".join(ctx["applicability"]["notes"]))
    return st


def get_state(request: Request) -> AppState:
    return request.app.state.brake


def require_ready(request: Request) -> AppState:
    st = get_state(request)
    if not st.ready:
        raise HTTPException(status_code=409, detail="The manual has not been processed yet. Place the PDF in data/source/ and run POST /api/ingestion/process.")
    return st
