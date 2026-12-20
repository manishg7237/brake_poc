"""Automated evaluation against questions.json. Every check is computed from the live system output."""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from ..engine.vehicle_profile import VehicleProfile

QUESTIONS = Path(__file__).with_name("questions.json")
AS_OF = date(2026, 12, 3)


def _n(s: str) -> str:
    return re.sub(r"\s+", "", s.lower())


def _pages_ok(cits: list[dict[str, Any]], q: dict[str, Any]) -> bool:
    pages = q.get("expected_pages")
    if not pages:
        return True
    ok = any(c.get("printed_page") in pages or any(p in pages for p in c.get("also_on_pages", [])) for c in cits)
    if ok and q.get("expected_section"):
        ok = any(c.get("section") == q["expected_section"] for c in cits if c.get("printed_page") in pages)
    return ok


def _run_one(st, q: dict[str, Any]) -> dict[str, Any]:
    r: dict[str, Any] = {"id": q["id"], "category": q["category"], "type": q["type"], "question": q["question"],
                         "expected_answer": q["expected_answer"], "expected_pages": q.get("expected_pages"),
                         "expected_section": q.get("expected_section")}
    checks: dict[str, bool] = {}
    if q["type"] == "ask":
        res = st.qa.ask(q["question"])
        r["answer_mode"] = res["answer_mode"]
        r["actual_answer"] = res["answer"]; r["citations"] = [{k: c.get(k) for k in ("citation_id", "printed_page", "pdf_page", "section")} for c in res["citations"]]
        if q.get("expect_insufficient"):
            checks["insufficient_evidence_reported"] = not res["sufficient_evidence"]
            if q.get("expected_gap"):
                checks["expected_gap_code"] = any(g["code"] == q["expected_gap"] for g in res["knowledge_gaps"])
            checks["no_fabricated_value"] = not re.search(r"\b\d+\s*(km|miles|months|years)\b", res["answer"].lower().replace("kilometres", "km")) or "does not" in res["answer"].lower()
            r["citation_correct"] = True
        else:
            checks["answer_contains_expected_facts"] = all(k in _n(res["answer"]) for k in q["key_facts"])
            r["citation_correct"] = _pages_ok(res["citations"], q)
            checks["citation_page_correct"] = r["citation_correct"]
            checks["sufficient_evidence"] = res["sufficient_evidence"]
    elif q["type"] == "troubleshoot":
        res = st.trouble.ask(q["question"])
        r["actual_answer"] = "; ".join(c["statement"] for c in res["possible_causes"]) or "; ".join(g["text"] for g in res["not_established_by_manual"])
        r["citations"] = [{k: c.get(k) for k in ("citation_id", "printed_page", "pdf_page", "section")} for c in res["citations"]]
        if q.get("expect_no_explicit_cause"):
            checks["no_invented_cause"] = not any(c["has_explicit_cause"] for c in res["possible_causes"])
            checks["gap_reported"] = bool(res["not_established_by_manual"])
            checks["safety_warning_present"] = bool(res["safety_warnings"])
            r["citation_correct"] = True
        else:
            blob = _n(" ".join(c["statement"] for c in res["possible_causes"]))
            checks["statement_found"] = all(k in blob for k in q["key_facts"])
            r["citation_correct"] = _pages_ok(res["citations"], q)
            checks["citation_page_correct"] = r["citation_correct"]
    else:
        profile = VehicleProfile.model_validate(q["profile"])
        res = st.recs.evaluate(profile, AS_OF)
        by = {i["rule_id"]: i for i in res["recommendations"]}
        r["actual_answer"] = "; ".join(f"{i['component']}: {i['status']}" for i in res["recommendations"])
        r["citations"] = [{k: c.get(k) for k in ("printed_page", "pdf_page", "section")} for i in res["recommendations"] for c in i["citations"]][:8]
        for rid, status in q.get("expected_statuses", {}).items():
            checks[f"{rid}={status}"] = by.get(rid, {}).get("status") == status
        for rid, bad in q.get("forbid_statuses_for", {}).items():
            checks[f"{rid} not in {bad}"] = by.get(rid, {}).get("status") not in bad
        if q.get("forbid_any_status"):
            checks[f"no {q['forbid_any_status']} anywhere"] = not any(i["status"] in q["forbid_any_status"] for i in res["recommendations"])
        if q.get("expect_context_note"):
            checks["context_note_present"] = bool(res["context_notes"])
        if q.get("expected_pages"):
            tgt = next(iter(q["expected_statuses"]))
            cits = by.get(tgt, {}).get("citations", [])
            r["citation_correct"] = any(c.get("printed_page") in q["expected_pages"] for c in cits)
            checks["citation_page_correct"] = r["citation_correct"]
        else:
            r["citation_correct"] = True
    r["checks"] = checks
    r["result"] = "PASS" if checks and all(checks.values()) else "FAIL"
    return r


def run_evaluation(st) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    qs = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    results = []
    for q in qs:
        try:
            results.append(_run_one(st, q))
        except Exception as e:  # noqa: BLE001 - a crashing case is a failed case, not a crashed run
            results.append({"id": q["id"], "category": q["category"], "type": q["type"], "question": q["question"],
                            "expected_answer": q["expected_answer"], "actual_answer": f"ERROR {type(e).__name__}: {e}", "checks": {}, "result": "FAIL",
                            "citation_correct": False})
    passed = sum(r["result"] == "PASS" for r in results)
    n_ask = sum(1 for r in results if "answer_mode" in r)
    n_llm = sum(1 for r in results if r.get("answer_mode") == "llm")
    by_type: dict[str, dict[str, int]] = {}
    for r in results:
        d = by_type.setdefault(r["type"], {"total": 0, "passed": 0}); d["total"] += 1; d["passed"] += r["result"] == "PASS"
    summary = {"total": len(results), "passed": passed, "failed": len(results) - passed, "pass_rate": round(passed / len(results), 3),
               "citation_correct": sum(bool(r.get("citation_correct")) for r in results), "by_type": by_type, "as_of": AS_OF.isoformat(),
               "llm_used": (f"{st.llm.provider}: {n_llm} of {n_ask} answers written by the LLM, the rest deterministic extractive" if n_llm
                            else "none - all answers deterministic extractive (no LLM answered)"),
               "llm_provider_configured": st.llm.provider,
               "embedding_backend": st.index_meta.get("embedding_backend")}
    return summary, results
