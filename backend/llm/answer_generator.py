"""Grounded answers. Retrieval first, then (optionally) an LLM that may only use the retrieved evidence.
Citations always come from the retrieved records; if the LLM is unavailable the answer is built deterministically."""
from __future__ import annotations

import re
from typing import Any

from ..config import Settings
from ..engine.citations import make_citation
from ..retrieval.hybrid_search import HybridSearcher, analyze_query
from ..retrieval.keyword_search import tokens
from .client import LLMClient, LLMError
from .prompts import SYSTEM_QA, qa_prompt

INTERVAL_RE = re.compile(r"\b(how often|interval|every|when (should|do|to|must)|due\b|schedule|mileage|how long|how many (km|kms|kilometres|kilometers|miles|years|months)|after how (many|long)|replaced? (after|every))\b", re.I)
SAFETY_RE = re.compile(r"warning light|pedal|pulling|grind|fail|leak|no brakes|brakes? (not|don't|dont)", re.I)
GAP_TOPICS = [(r"fluid", "brake_fluid_renewal_interval"), (r"hose|pipe|union", "brake_hose_inspection_interval"),
              (r"\bdiscs?\b|rotor", "brake_disc_replacement_interval"), (r"\bpads?\b|lining", "service_pad_inspection_interval")]
OUT_OF_SCOPE = re.compile(r"\b(tyres?|tires?|engine oil|spark plugs?|gearbox|transmission|battery|coolant|air filter|wiper|suspension|clutch (plate|disc))\b", re.I)
FOLLOWUP_HINT = re.compile(r"\b(front|rear|hand ?brake|pad|disc|fluid|hose|caliper|abs|booster)\b", re.I)


def clean_fact_text(t: str) -> str:
    return re.sub(r"\s*\[[^\]]*\]", "", t).strip()


def coverage(question: str, texts: list[str]) -> float:
    q = [t for t in tokens(question) if len(t) > 2]
    if not q:
        return 1.0
    words = set(re.findall(r"[a-z0-9]+", " ".join(texts).lower()))
    def has(t: str) -> bool:
        return t in words or (len(t) >= 5 and any(w.startswith(t[:5]) for w in words))
    return sum(1 for t in q if has(t)) / len(q)


def best_sentences(text: str, question: str, n: int = 2, limit: int = 700) -> str:
    """Pick the sentences of a long passage that best match the question (so a key number is never cut off)."""
    body = re.sub(r"\s+", " ", re.sub(r"^[^\n]*\(printed page [^)]*\)\s*\n?", "", text)).strip()
    if len(body) <= limit:
        return body
    qt = {t[:5] for t in tokens(question) if len(t) > 2}
    sents = re.split(r"(?<=[.!?])\s+", body)
    scored = sorted(range(len(sents)), key=lambda i: -sum(1 for w in re.findall(r"[a-z0-9]+", sents[i].lower()) if w[:5] in qt))
    keep = sorted(scored[:n])
    return " ".join(sents[i] for i in keep)[:limit]


class AnswerGenerator:
    def __init__(self, searcher: HybridSearcher, llm: LLMClient, rules: list[dict[str, Any]], settings: Settings):
        self.searcher, self.llm, self.rules, self.settings = searcher, llm, rules, settings

    def _condense(self, question: str, history: list[dict[str, str]] | None) -> str:
        if history and len(tokens(question)) <= 5 and not FOLLOWUP_HINT.search(question):
            prev = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
            return f"{prev} {question}".strip()
        return question

    def _gap_for(self, question: str) -> dict[str, Any] | None:
        if not INTERVAL_RE.search(question):
            return None
        q = question.lower()
        for rx, rid in GAP_TOPICS:
            if re.search(rx, q):
                rule = next((r for r in self.rules if r["rule_id"] == rid), None)
                if rule and not rule["established"]:
                    return rule
        return None

    def ask(self, question: str, history: list[dict[str, str]] | None = None, subsystem: str | None = None) -> dict[str, Any]:
        query = self._condense(question, history)
        hits = self.searcher.search(query, k=self.settings.top_k, subsystem=subsystem)
        analysis = analyze_query(query)
        evidence = hits[:5]
        cits = []
        for i, h in enumerate(evidence, 1):
            c = make_citation(h["chunk"], cid=f"E{i}")
            if h.get("also_on_pages"):
                c["also_on_pages"] = h["also_on_pages"]
            c["text"] = clean_fact_text(c["text"]) if str(h["chunk"]["chunk_id"]).startswith("K-") else c["text"]
            cits.append(c)
        gap = self._gap_for(query)
        cov = coverage(query, [e["chunk"]["text"] for e in evidence[:3]])
        oos = OUT_OF_SCOPE.search(query)
        sufficient = bool(evidence) and cov >= 0.34 and gap is None and not oos
        gaps = []
        if gap:
            gaps.append({"code": gap["rule_id"], "text": gap["requirement"]})
        if oos:
            gaps.append({"code": "OUT_OF_SCOPE", "text": f"'{oos.group(0)}' is outside the ingested brake-manual pages; the uploaded manual does not establish an answer."})
        elif not sufficient and gap is None:
            gaps.append({"code": "LOW_EVIDENCE_COVERAGE", "text": f"Only {cov:.0%} of the question's key terms occur in the best-matching passages."})
        safety = ("For braking-performance concerns, have the vehicle inspected by a qualified technician before further driving. "
                  "(Application safety guidance, not manufacturer text.)") if SAFETY_RE.search(question) else None

        used_llm, fallback, answer = False, None, ""
        if sufficient and self.llm.provider != "none":
            try:
                raw = self.llm.generate(SYSTEM_QA, qa_prompt(question, [{**c} for c in cits], history))
                refs = {int(n) for n in re.findall(r"\[E(\d+)\]", raw)}
                if refs and all(1 <= n <= len(cits) for n in refs):
                    answer, used_llm = raw, True
                else:
                    fallback = "LLM answer had no valid evidence citations; deterministic answer used instead."
            except LLMError as e:
                fallback = str(e)
        elif self.llm.provider != "none":
            fallback = "Evidence insufficient; LLM not called."
        if not answer:
            answer = self._extractive(question, evidence, cits, sufficient, gap, analysis.get("subsystem"))
        return {"question": question, "answer": answer, "answer_mode": "llm" if used_llm else "extractive",
                "llm": {"used": used_llm, "provider": self.llm.provider, "model": self.llm.model, "fallback_reason": fallback},
                "sufficient_evidence": sufficient, "knowledge_gaps": gaps, "safety_note": safety, "citations": cits,
                "retrieval": {"query_used": query, "analysis": analysis, "coverage": round(cov, 2), "engine": self.searcher.info(),
                              "hits": [{"rank": h["rank"], "chunk_id": h["chunk"]["chunk_id"], "score": round(h["score"], 5),
                                        "vector_rank": h["vector_rank"], "keyword_rank": h["keyword_rank"], "boosts": h["boosts"]} for h in hits]}}

    def _extractive(self, q: str, evidence: list[dict[str, Any]], cits: list[dict[str, Any]], sufficient: bool, gap: dict[str, Any] | None,
                    focus_sub: str | None = None) -> str:
        lines: list[str] = []
        if gap:
            lines.append(f"The uploaded manual does not establish this: {gap['requirement']}")
            rel = [(i, c) for i, c in enumerate(cits, 1) if c["content_type"] in ("warning", "specification", "procedure_note")][:2]
            if rel:
                lines.append("What the manual does say that is related:")
                lines += [f"â€¢ {c['text'][:260]} [E{i}]" for i, c in rel]
            return "\n".join(lines)
        if not sufficient:
            return ("The uploaded brake manual does not contain enough information to answer this question. "
                    "No passage matched the key terms closely enough to be used as evidence.")
        top = evidence[0]["score"]
        shown = 0
        has_focus = bool(focus_sub) and any(h["chunk"].get("subsystem") == focus_sub for h in evidence)
        for i, (h, c) in enumerate(zip(evidence, cits), 1):
            if has_focus and h["chunk"].get("subsystem") != focus_sub:
                continue                      # the question named front/rear/handbrake: do not mix in other sub-systems
            if shown >= 3 or (shown and h["score"] < 0.8 * top):
                break
            if str(h["chunk"]["chunk_id"]).startswith("K-"):
                body = c["text"]
            elif h["chunk"]["content_type"] == "procedure":
                body = re.sub(r"\s+", " ", re.sub(r"^[^\n]*\n", "", c["text"]))[:900]
            else:
                body = best_sentences(c["text"], q)
            lines.append(f"â€¢ {body} [E{i}]")
            shown += 1
        return "\n".join(lines)
