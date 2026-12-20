"""Hybrid retrieval: FAISS vector search + SQLite FTS5 keyword search -> Reciprocal Rank Fusion -> metadata
boosts/filters -> optional cross-encoder reranking."""
from __future__ import annotations

import re
from typing import Any

from ..database.db import Database
from .embeddings import Embedder
from .keyword_search import KeywordSearch
from .reranker import Reranker
from .vector_store import VectorStore


def rrf_fuse(rank_lists: list[list[str]], k: int = 60) -> dict[str, float]:
    """score(d) = sum over lists of 1 / (k + rank), rank starting at 1."""
    scores: dict[str, float] = {}
    for lst in rank_lists:
        for r, cid in enumerate(lst, start=1):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + r)
    return scores


def analyze_query(q: str) -> dict[str, Any]:
    t = q.lower()
    a: dict[str, Any] = {"subsystem": None, "component": None, "intent": []}
    if re.search(r"hand ?brake|parking brake|handbrake|lever", t): a["subsystem"] = "Hand Brake"
    elif re.search(r"\bfront\b", t): a["subsystem"] = "Front Disc Brake"
    elif re.search(r"\brear\b", t): a["subsystem"] = "Rear Disc Brakes"
    elif re.search(r"\babs\b|anti-lock|\bdsc\b|stability|traction", t): a["subsystem"] = "Anti-lock Braking System (ABS)"
    elif re.search(r"master cylinder|reservoir|pedal box", t): a["subsystem"] = "Brake Actuation System"
    elif re.search(r"booster|servo|vacuum|bleeding|amds", t): a["subsystem"] = "Power Brake System"
    if re.search(r"\bpads?\b|lining", t): a["component"] = "pad"
    elif re.search(r"\bdiscs?\b|rotor", t): a["component"] = "disc"
    elif re.search(r"fluid|dot ?4", t): a["component"] = "fluid"
    elif re.search(r"hose|pipe|union", t): a["component"] = "hose"
    elif re.search(r"caliper", t): a["component"] = "caliper"
    if re.search(r"minimum|maximum|thickness|specification|specified|spec\b|limit|torque|nm\b|runout|how thick|what type|which", t): a["intent"].append("specification")
    if re.search(r"squeal|squeak|noise|grind|vibrat|judder|warning|light|lamp|pull|pedal feel|spongy|soft|symptom|cause|why", t): a["intent"].append("troubleshooting")
    if re.search(r"inspect|check|interval|schedule|how often|renew|replace|service|maintenance|due|every", t): a["intent"].append("maintenance")
    if not a["intent"] or "specification" not in a["intent"]:
        if re.search(r"how (do|to|should|can)|steps?\b|procedure|order|adjust|install|remove|bleed|bled|fit\b|after (adjust|fit|install)", t):
            a["intent"].append("procedure")
    return a


def _norm(s: str) -> str:
    return re.sub(r"\W+", " ", s.lower()).strip()


class HybridSearcher:
    def __init__(self, db: Database, embedder: Embedder, store: VectorStore, reranker: Reranker | None,
                 candidates: int = 30, rrf_k: int = 60):
        self.db, self.embedder, self.store, self.reranker = db, embedder, store, reranker
        self.kw = KeywordSearch(db)
        self.candidates, self.rrf_k = candidates, rrf_k
        self._cache: dict[str, dict[str, Any]] = {}

    def _chunk(self, cid: str) -> dict[str, Any]:
        if cid not in self._cache:
            got = self.db.get_chunks([cid])
            self._cache[cid] = got[0] if got else {}
        return self._cache[cid]

    def search(self, query: str, k: int = 6, subsystem: str | None = None, content_types: list[str] | None = None,
               auto_boost: bool = True) -> list[dict[str, Any]]:
        vec = self.store.search(self.embedder.encode_query(query), self.candidates)
        key = self.kw.search(query, self.candidates)
        fused = rrf_fuse([[c for c, _ in vec], [c for c, _ in key]], self.rrf_k)
        vrank = {c: i for i, (c, _) in enumerate(vec, 1)}
        krank = {c: i for i, (c, _) in enumerate(key, 1)}
        vsim = dict(vec)
        an = analyze_query(query) if auto_boost else {"subsystem": None, "component": None, "intent": []}
        hits: list[dict[str, Any]] = []
        for cid, score in fused.items():
            ch = self._chunk(cid)
            if not ch:
                continue
            if subsystem and ch.get("subsystem") != subsystem:
                continue
            if content_types and ch.get("content_type") not in content_types:
                continue
            boosts = []
            text = re.sub(r"(front|rear) disc brakes?", " ", (ch["text"] + " " + (ch.get("heading") or "")).lower())
            sub = ch.get("subsystem")
            if an["subsystem"] and sub == an["subsystem"]:
                score *= 1.35; boosts.append("subsystem")
            comp = an["component"]
            if comp == "pad":
                if re.search(r"\bpad|lining", text): score *= 1.25; boosts.append("component:pad")
                elif re.search(r"\bdisc", text): score *= 0.8; boosts.append("penalty:disc-for-pad-query")
            elif comp == "disc":
                if re.search(r"\bdisc", text): score *= 1.25; boosts.append("component:disc")
                elif re.search(r"\bpad|lining", text): score *= 0.8; boosts.append("penalty:pad-for-disc-query")
            elif comp == "fluid" and "fluid" in text:
                score *= 1.2; boosts.append("component:fluid")
            elif comp == "hose" and re.search(r"hose|union|pipe", text):
                score *= 1.2; boosts.append("component:hose")
            ct = ch.get("content_type")
            if str(cid).startswith("K-") and ct == "specification" and comp in ("disc", "pad", "fluid"):
                m = re.search(r"\[([^;\]]*);", ch["text"])
                fact_comp = (m.group(1) if m else "").lower()
                if comp not in fact_comp:                       # e.g. a brake-fluid or torque fact for a question about discs
                    score *= 0.6; boosts.append("penalty:other-component")
            if "specification" in an["intent"] and ct == "specification": score *= 1.25; boosts.append("intent:specification")
            if "troubleshooting" in an["intent"] and ct in ("troubleshooting", "warning", "procedure_note"): score *= 1.2; boosts.append("intent:troubleshooting")
            if "maintenance" in an["intent"] and ct in ("schedule", "procedure_fact"): score *= 1.25; boosts.append("intent:maintenance")
            if "procedure" in an["intent"] and ct in ("procedure", "procedure_note"): score *= 1.3; boosts.append("intent:procedure")
            if ct == "repair_code" and not re.search(r"\bcode|\brot\b|labour|operation time", query.lower()):
                score *= 0.55; boosts.append("penalty:repair-code")
            if str(cid).startswith("K-"):
                score *= 1.3 if "specification" in an["intent"] else 1.1
            hits.append({"chunk": ch, "score": score, "vector_rank": vrank.get(cid), "keyword_rank": krank.get(cid),
                         "vector_similarity": vsim.get(cid), "boosts": boosts})
        hits.sort(key=lambda h: -h["score"])
        # collapse duplicate boxed warnings that repeat verbatim on several pages
        out, seen = [], {}
        for h in hits:
            n = _norm(h["chunk"]["text"].split(":", 1)[-1])
            if n in seen:
                seen[n].setdefault("also_on_pages", []).append(h["chunk"].get("printed_page"))
                continue
            seen[n] = h
            out.append(h)
        top = out[: max(k, 12)] if self.reranker and self.reranker.active else out[:k]
        if self.reranker and self.reranker.active:
            top = self.reranker.rerank(query, top)[:k]
        for i, h in enumerate(top, 1):
            h["rank"] = i
        return top

    def info(self) -> dict[str, Any]:
        return {"embedding_backend": self.embedder.backend, "embedding_model": self.embedder.model,
                "vector_engine": self.store.engine, "vectors": len(self.store.ids),
                "reranker_active": bool(self.reranker and self.reranker.active)}
