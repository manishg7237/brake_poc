"""Vehicle profile, manual Q&A, maintenance, troubleshooting, sources, evaluation."""
from __future__ import annotations

import json
import re
from datetime import date
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from pydantic import ValidationError

from ...engine.vehicle_context import (contextual_layer, initialize_context, maintenance_prerequisites, optional_followups,
                                       troubleshooting_layer, vehicle_label)
from ...engine.vehicle_profile import VehicleProfile, check_applicability
from ...ingestion.pipeline import list_source_pdfs, run_ingestion
from ...evaluation.runner import run_evaluation
from ...llm.client import LLMError
from ...llm.prompts import SYSTEM_SUMMARY
from ...schemas.models import AskRequest, AskResponse, EvaluateRequest, ProfileResponse, TroubleshootRequest
from ..dependencies import AppState, get_state, load_profile, require_ready, require_vehicle

router = APIRouter()


def _register(profile: VehicleProfile, st: AppState) -> dict[str, Any]:
    """Step 2 - vehicle context initialisation."""
    if not st.ready:                                    # first run: process the manual automatically
        if not list_source_pdfs(st.settings):
            raise HTTPException(404, f"No manual PDF found in {st.settings.source_dir}. Place the brake manual there first.")
        if not st.lock.acquire(blocking=False):
            raise HTTPException(409, "The manual is being processed; try again in a moment")
        try:
            run_ingestion(st.settings, st.db, force=False)
            st.load()
        finally:
            st.lock.release()
    rp = st.settings.extracted_dir / "extraction_report.json"
    report = json.loads(rp.read_text(encoding="utf-8")) if rp.exists() else None
    ctx = initialize_context(profile, st.knowledge, st.rules, report, [p.name for p in list_source_pdfs(st.settings)])
    ts = st.db.save_profile(json.loads(profile.model_dump_json()))
    ctx["initialized_at"] = ts
    st.db.save_context(ctx)
    return {"profile": profile, "context": ctx}


@router.post("/vehicle/register", tags=["vehicle"])
def register_vehicle(profile: VehicleProfile, st: AppState = Depends(get_state)) -> dict[str, Any]:
    """Step 1+2: save the vehicle and initialise its context (coverage validation, applicable specs, rules)."""
    if profile.mileage_km is None or profile.manufacturing_year is None:
        raise HTTPException(422, "Manufacturing year and current mileage are required to register a vehicle")
    return _register(profile, st)


@router.post("/vehicle/profile", tags=["vehicle"])
def save_profile(profile: VehicleProfile, st: AppState = Depends(get_state)) -> dict[str, Any]:
    """Update an existing vehicle (re-initialises the context)."""
    return _register(profile, st)


@router.patch("/vehicle/profile", tags=["vehicle"])
def patch_profile(patch: dict[str, Any] = Body(...), st: AppState = Depends(get_state)) -> dict[str, Any]:
    """Merge a few answers (e.g. a missing measurement) into the saved vehicle without re-entering anything."""
    cur = load_profile(st)
    if cur is None:
        raise HTTPException(428, "Register your vehicle first")
    data = json.loads(cur.model_dump_json())
    for k, v in patch.items():
        if k == "measurements" and isinstance(v, dict):
            data["measurements"].update(v)
        elif k.startswith("measurements."):
            data["measurements"][k.split(".", 1)[1]] = v
        else:
            data[k] = v
    try:
        merged = VehicleProfile.model_validate(data)
    except ValidationError as e:
        raise HTTPException(422, "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()))
    return _register(merged, st)


@router.get("/vehicle/profile", tags=["vehicle"], response_model=ProfileResponse)
def get_profile(st: AppState = Depends(get_state)) -> ProfileResponse:
    got = st.db.load_profile()
    if not got:
        return ProfileResponse(exists=False)
    return ProfileResponse(exists=True, profile=VehicleProfile.model_validate(got[0]), updated_at=got[1])


@router.get("/vehicle/context", tags=["vehicle"])
def get_context(st: AppState = Depends(get_state)) -> dict[str, Any]:
    ctx = st.db.load_context()
    got = st.db.load_profile()
    if not ctx or not got:
        return {"registered": False, "dashboard_enabled": False, "manual_ready": st.ready,
                "manual_pdfs": [p.name for p in list_source_pdfs(st.settings)]}
    return {**ctx, "manual_ready": st.ready, "profile": got[0]}


@router.delete("/vehicle", tags=["vehicle"])
def reset_vehicle(st: AppState = Depends(get_state)) -> dict[str, bool]:
    """Forget the registered vehicle (used to start a new demo / register another car)."""
    with st.db.conn() as c:
        c.execute("DELETE FROM vehicle_profile"); c.execute("DELETE FROM vehicle_context")
    return {"ok": True}


SYMPTOM_Q = re.compile(r"\b(cause|causes|caused|why|noise|squeal\w*|squeak\w*|grind\w*|vibrat\w*|judder|warning (light|lamp)|pull\w*|pedal feel|spongy|symptom)\b", re.I)


def _symptom_answer(question: str, st: AppState) -> dict[str, Any]:
    """Symptom-type questions use the same evidence rules as the Troubleshooting tab (causes only if the manual states them)."""
    tr = st.trouble.ask(question)
    lines = [f"â€¢ {c['statement']} [E{c['citation'] + 1}]" for c in tr["possible_causes"][:5]]
    answer = ("The manual states the following for this symptom:\n" + "\n".join(lines)) if lines else \
        "The uploaded manual does not state a cause for this symptom. " + " ".join(g["text"] for g in tr["not_established_by_manual"][:1])
    rel = [f"â€¢ {r['text']} [E{r['citation'] + 1}]" for r in tr["related_references"][:3]]
    if rel:
        answer += "\nRelated manual statements and limits (references only, not stated causes):\n" + "\n".join(rel)
    return {"question": question, "answer": answer, "answer_mode": "troubleshooting", "sufficient_evidence": bool(lines),
            "knowledge_gaps": [{"code": "NO_STATED_CAUSE", "text": g["text"]} for g in tr["not_established_by_manual"]],
            "safety_note": tr["safety_warnings"][0] if tr["safety_warnings"] else None, "citations": tr["citations"],
            "llm": {"used": False, "provider": st.llm.provider, "model": st.llm.model, "fallback_reason": "answered by the evidence-based troubleshooting engine"},
            "retrieval": {"query_used": question, "analysis": {}, "coverage": 1.0, "engine": st.searcher.info(), "hits": []}}


@router.post("/manual/ask", tags=["manual"], response_model=AskResponse)
def ask(req: AskRequest, st: AppState = Depends(require_vehicle)) -> dict[str, Any]:
    profile = load_profile(st)
    layer = contextual_layer(req.question, profile, st.recs)
    if layer["override"]:
        ov = layer["override"]
        res: dict[str, Any] = {"question": req.question, "answer": ov["answer"], "answer_mode": "rule_engine",
                               "sufficient_evidence": bool(ov["citations"]), "knowledge_gaps": [], "safety_note": None, "citations": ov["citations"],
                               "llm": {"used": False, "provider": st.llm.provider, "model": st.llm.model, "fallback_reason": "answered by the deterministic rule engine"},
                               "retrieval": {"query_used": req.question, "analysis": {}, "coverage": 1.0, "engine": st.searcher.info(), "hits": []}}
    elif SYMPTOM_Q.search(req.question) and st.trouble.classify(req.question):
        res = _symptom_answer(req.question, st)
    else:
        res = st.qa.ask(req.question, [t.model_dump() for t in req.history], req.subsystem)
    res.update({k: layer[k] for k in ("intent", "vehicle_summary", "vehicle_assessment", "vehicle_answer", "needs_information")})
    return res


@router.post("/maintenance/evaluate", tags=["maintenance"])
def evaluate(req: EvaluateRequest, st: AppState = Depends(require_vehicle)) -> dict[str, Any]:
    profile = req.profile or load_profile(st)
    blocking = maintenance_prerequisites(profile)
    if blocking:
        return {"evaluated_on": (req.as_of or date.today()).isoformat(), "personalised": False, "vehicle_summary": vehicle_label(profile),
                "applicability": check_applicability(profile), "recommendations": [], "needs_information": blocking, "context_notes": [], "missing_information": [],
                "summary": {"overall_status": "INSUFFICIENT_INFORMATION", "counts": {}, "headline": "A personalised recommendation needs some vehicle information first"},
                "narrative": None, "follow_up_questions": []}
    res = st.recs.evaluate(profile, req.as_of)
    res.update({"personalised": True, "vehicle_summary": vehicle_label(profile), "needs_information": [], "follow_up_questions": optional_followups(profile),
                "vehicle": profile.model_dump(mode="json", exclude={"measurements", "service_history"}), "narrative": None})
    if req.narrative and st.llm.provider != "none" and res["recommendations"]:
        findings = "\n".join(f"- {r['component']}: {r['status']} - {r['reason']}" for r in res["recommendations"])
        try:
            res["narrative"] = {"text": st.llm.generate(SYSTEM_SUMMARY, findings, 300), "provider": st.llm.provider, "model": st.llm.model}
        except LLMError as e:
            res["narrative"] = {"text": None, "error": str(e)}
    return res


@router.post("/troubleshooting/ask", tags=["troubleshooting"])
def troubleshoot(req: TroubleshootRequest, st: AppState = Depends(require_vehicle)) -> dict[str, Any]:
    res = st.trouble.ask(req.symptoms)
    res.update(troubleshooting_layer([c["id"] for c in res["symptom_categories"]], load_profile(st), st.recs))
    return res


@router.get("/maintenance/rules", tags=["maintenance"])
def rules(st: AppState = Depends(require_ready)) -> list[dict[str, Any]]:
    return st.rules


@router.get("/sources/search", tags=["sources"])
def search_sources(q: str = Query(..., min_length=2, max_length=300), limit: int = Query(8, ge=1, le=30), subsystem: str | None = None,
                   content_type: str | None = None, st: AppState = Depends(require_ready)) -> dict[str, Any]:
    hits = st.searcher.search(q, k=limit, subsystem=subsystem, content_types=[content_type] if content_type else None)
    return {"query": q, "engine": st.searcher.info(), "results": [
        {"rank": h["rank"], "score": round(h["score"], 5), "vector_rank": h["vector_rank"], "keyword_rank": h["keyword_rank"], "boosts": h["boosts"],
         "also_on_pages": h.get("also_on_pages", []), "chunk": h["chunk"]} for h in hits]}


@router.get("/sources/tables", tags=["sources"])
def tables(pdf_page: int | None = None, st: AppState = Depends(require_ready)) -> list[dict[str, Any]]:
    p = st.settings.processed_dir / "tables.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    return [t for t in data if pdf_page is None or t["pdf_page"] == pdf_page]


@router.get("/sources/page/{pdf_page}", tags=["sources"])
def page(pdf_page: int, st: AppState = Depends(require_ready)) -> dict[str, Any]:
    pages = json.loads((st.settings.processed_dir / "pages.json").read_text(encoding="utf-8"))
    pg = next((p for p in pages if p["meta"]["pdf_page"] == pdf_page), None)
    if not pg:
        raise HTTPException(404, f"PDF page {pdf_page} not found")
    return {"meta": pg["meta"], "text": pg["text"], "n_images": pg["n_images"], "diagram_text_items_not_processed": pg["n_diagram_text"],
            "chunks": [c for c in st.db.get_chunks() if c["pdf_page"] == pdf_page]}


@router.get("/sources/chunk/{chunk_id}", tags=["sources"])
def chunk(chunk_id: str, st: AppState = Depends(require_ready)) -> dict[str, Any]:
    got = st.db.get_chunks([chunk_id])
    if not got:
        raise HTTPException(404, "Chunk not found")
    return got[0]


@router.post("/evaluation/run", tags=["evaluation"])
def evaluation_run(st: AppState = Depends(require_ready)) -> dict[str, Any]:
    summary, results = run_evaluation(st)
    st.db.save_evaluation(summary, results)
    (st.settings.extracted_dir / "evaluation_results.json").write_text(json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=1))
    return {"summary": summary, "results": results}


@router.get("/evaluation/latest", tags=["evaluation"])
def evaluation_latest(st: AppState = Depends(get_state)) -> dict[str, Any]:
    got = st.db.latest_evaluation()
    if not got:
        raise HTTPException(404, "No evaluation has been run yet")
    return got
