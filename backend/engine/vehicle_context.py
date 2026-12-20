"""Vehicle-first layer.

* initialize_context():  Step 2 - validate manual coverage, identify applicable specifications, load rules, persist context.
* contextual_layer():    Step 4 - every question automatically uses the registered vehicle (no re-entry), asks for the
                         information that is missing, and attaches deterministic, cited vehicle-specific findings.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from .recommendation_engine import PRIORITY, RecommendationEngine
from .vehicle_profile import VehicleProfile, check_applicability

FIELDS: dict[str, tuple[str, str]] = {
    "last_service_date": ("Date of the last service", "date"),
    "last_service_mileage_km": ("Mileage at the last service (km)", "number"),
    "last_brake_fluid_date": ("Date the brake fluid was last replaced", "date"),
    "last_brake_pad_date": ("Date the brake pads were last replaced", "date"),
    "last_brake_disc_date": ("Date the brake discs were last replaced", "date"),
    "measurements.front_disc_thickness_mm": ("Front brake disc thickness (mm)", "number"),
    "measurements.rear_disc_thickness_mm": ("Rear brake disc thickness (mm)", "number"),
    "measurements.front_pad_lining_mm": ("Front brake pad lining thickness (mm)", "number"),
    "measurements.rear_pad_lining_mm": ("Rear brake pad lining thickness (mm)", "number"),
    "measurements.handbrake_pad_lining_mm": ("Handbrake pad lining thickness (mm)", "number"),
    "measurements.front_disc_runout_um": ("Front disc runout (Î¼m)", "number"),
    "measurements.rear_disc_runout_um": ("Rear disc runout (Î¼m)", "number"),
    "measurements.handbrake_lever_clicks": ("Handbrake lever clicks", "number"),
}
STATUS_WORD = {"URGENT_PROFESSIONAL_INSPECTION": "URGENT â€“ professional inspection", "DUE": "Due", "INSPECTION_REQUIRED": "Inspection required",
               "UPCOMING": "Upcoming", "INSUFFICIENT_INFORMATION": "Insufficient information", "NOT_DUE": "Not due on available information"}

# (question regex, rule ids evaluated for this vehicle, fields needed to personalise)
COMPONENT_INTENTS: list[tuple[str, list[str], list[str]]] = [
    (r"front.{0,25}(disc|rotor)|(disc|rotor).{0,25}front", ["front_disc_min_thickness", "front_disc_runout"], ["measurements.front_disc_thickness_mm"]),
    (r"rear.{0,25}(disc|rotor)|(disc|rotor).{0,25}rear", ["rear_disc_min_thickness", "rear_disc_runout"], ["measurements.rear_disc_thickness_mm"]),
    (r"front.{0,25}(pad|lining)|(pad|lining).{0,25}front", ["front_pad_min_lining"], ["measurements.front_pad_lining_mm"]),
    (r"rear.{0,25}(pad|lining)|(pad|lining).{0,25}rear", ["rear_pad_min_lining"], ["measurements.rear_pad_lining_mm"]),
    (r"hand ?brake.{0,25}(pad|lining)|parking.{0,25}(pad|lining)", ["handbrake_pad_min_lining"], ["measurements.handbrake_pad_lining_mm"]),
    (r"hand ?brake.{0,30}(adjust|click|travel|cable)", ["handbrake_cable_adjustment"], ["measurements.handbrake_lever_clicks"]),
    (r"(when|how often|replace|renew|change|interval|due).{0,40}fluid|fluid.{0,40}(when|how often|replace|renew|change|interval|due)",
     ["brake_fluid_renewal_interval"], ["last_brake_fluid_date"]),
    (r"\b(disc|rotor)s?\b", ["front_disc_min_thickness", "rear_disc_min_thickness"], ["measurements.front_disc_thickness_mm", "measurements.rear_disc_thickness_mm"]),
    (r"\b(pad|lining)s?\b", ["front_pad_min_lining", "rear_pad_min_lining", "handbrake_pad_min_lining"], ["measurements.front_pad_lining_mm", "measurements.rear_pad_lining_mm"]),
]
DUE_RE = re.compile(r"\b(due|overdue|outstanding)\b|what.{0,30}(maintenance|service|brake work)|needs?.{0,15}(done|replac|servic|inspect)", re.I)
VEHICLE_WORD = re.compile(r"\b(my|our|this|the)\b.{0,20}\b(vehicle|car|vantage|brakes?)\b|\bmy\b", re.I)


def get_value(p: VehicleProfile, field: str) -> Any:
    if field.startswith("measurements."):
        return getattr(p.measurements, field.split(".", 1)[1], None)
    return getattr(p, field, None)


def need(field: str, why: str, blocking: bool) -> dict[str, Any]:
    label, kind = FIELDS[field]
    return {"field": field, "label": label, "input": kind, "why": why, "blocking": blocking}


def vehicle_label(p: VehicleProfile) -> str:
    return " ".join(x for x in [str(p.manufacturing_year) if p.manufacturing_year else "", p.manufacturer, p.model, p.variant or ""] if x) + \
        (f" Â· {int(p.mileage_km):,} km" if p.mileage_km is not None else "")


# ------------------------------------------------------------------ Step 2
def initialize_context(p: VehicleProfile, knowledge: dict[str, Any], rules: list[dict[str, Any]], report: dict[str, Any] | None,
                       source_docs: list[str]) -> dict[str, Any]:
    app = check_applicability(p)
    facts = [f for f in knowledge.get("facts", []) if f["kind"] == "specification" and f["value"] is not None]
    used = {r["fact_id"] for r in rules if r.get("fact_id")}
    specs = [{"fact_id": f["fact_id"], "parameter_key": f["parameter_key"], "component": f["component"], "parameter": f["parameter"],
              "value_text": f["value_text"].split(" | ")[0], "unit": f["unit"], "printed_page": f["printed_page"], "pdf_page": f["pdf_page"],
              "section": f["section"], "flags": f["flags"], "used_by_rules": f["fact_id"] in used} for f in facts] if app["supported"] else []
    est = [r for r in rules if r["established"]]
    gaps = [r for r in rules if not r["established"]]
    warnings: list[str] = []
    if app["supported"]:
        versions = (report or {}).get("applicability", {}).get("document_versions", {})
        if len(versions) > 1:
            warnings.append("The manual pages carry different document versions (" + "; ".join(f"{k}: p.{v[0]}â€¦{v[-1]}" for k, v in versions.items()) + ").")
        for g in (knowledge.get("gaps") or []):
            if g["code"] == "NO_MAINTENANCE_SCHEDULE":
                warnings.append("The ingested manual has no maintenance schedule: time/mileage intervals (e.g. brake fluid renewal) are not established.")
        n_flag = sum(1 for s in specs if s["flags"])
        if n_flag:
            warnings.append(f"{n_flag} specification value(s) have unit/print anomalies that the rules treat as declared assumptions.")
    essential_missing = [f for f, v in (("mileage_km", p.mileage_km), ("manufacturing_year", p.manufacturing_year)) if v is None]
    return {"registered": True, "dashboard_enabled": app["supported"] and not essential_missing, "vehicle_label": vehicle_label(p),
            "applicability": app, "manual": {"source_documents": source_docs, "document_versions": (report or {}).get("applicability", {}).get("document_versions", {}),
                                             "pages": (report or {}).get("summary", {}).get("total_pdf_pages")},
            "applicable_specifications": specs, "rules": {"established": len(est), "not_established": len(gaps),
                                                          "list": [{"rule_id": r["rule_id"], "component": r["component"], "established": r["established"],
                                                                    "requirement": r["requirement"]} for r in rules] if app["supported"] else []},
            "essential_information_missing": essential_missing, "warnings": warnings}


# ------------------------------------------------------------------ Step 4
def contextual_layer(question: str, p: VehicleProfile, engine: RecommendationEngine, today: date | None = None) -> dict[str, Any]:
    q = question.lower()
    needs: list[dict[str, Any]] = []
    out: dict[str, Any] = {"intent": "manual_question", "vehicle_summary": vehicle_label(p), "vehicle_assessment": [], "vehicle_answer": None,
                           "needs_information": needs, "override": None}
    res = engine.evaluate(p, today)
    by = {i["rule_id"]: i for i in res["recommendations"]}

    if DUE_RE.search(q) and (VEHICLE_WORD.search(q) or "due" in q):
        out["intent"] = "maintenance_due"
        has_hist = any(get_value(p, f) for f in ("last_service_date", "last_service_mileage_km", "last_brake_fluid_date", "last_brake_pad_date", "last_brake_disc_date"))
        has_meas = any(v is not None for v in p.measurements.model_dump().values())
        if not has_hist and not has_meas:
            needs += [need("last_service_date", "Needed to judge whether any service interval has been reached", True),
                      need("last_brake_fluid_date", "Needed to judge brake-fluid age", True),
                      need("measurements.front_disc_thickness_mm", "Needed to compare the disc with the manufacturer minimum", True),
                      need("measurements.front_pad_lining_mm", "Needed to compare the pads with the manufacturer minimum", True)]
            out["override"] = {"answer": ("I can't give a personalised recommendation for your vehicle yet: no service history, replacement dates or brake "
                                          "measurements are recorded. Please provide the items below (any that you know) and I'll evaluate them "
                                          "against the manufacturer requirements."), "citations": []}
            return out
        items = [i for i in res["recommendations"] if i["status"] != "NOT_DUE"]
        cits: list[dict[str, Any]] = []
        lines = []
        for it in items[:8]:
            ref = ""
            if it["citations"]:
                c = dict(it["citations"][0]); c["citation_id"] = f"E{len(cits) + 1}"; cits.append(c); ref = f" [E{len(cits)}]"
            lines.append(f"â€¢ {it['component']}: {STATUS_WORD[it['status']]} â€” {it['reason']}{ref}")
        ok = [i["component"] for i in res["recommendations"] if i["status"] == "NOT_DUE"]
        text = f"For your {vehicle_label(p)}, based on the data recorded and the manufacturer manual:\n" + "\n".join(lines)
        if ok:
            text += f"\nNot due on the available information: {', '.join(ok)}."
        out["override"] = {"answer": text, "citations": cits}
        out["vehicle_assessment"] = items
        for it in items:
            for m in it["missing_information"]:
                pass
        return out

    wanted: list[str] = []
    fields: list[str] = []
    for rx, rids, flds in COMPONENT_INTENTS:
        if re.search(rx, q):
            wanted, fields = rids, flds
            break
    if wanted:
        items = [by[r] for r in wanted if r in by]
        out["vehicle_assessment"] = items
        lines = []
        for it in items:
            if it["status"] == "INSUFFICIENT_INFORMATION" and it["requirement_established"]:
                continue
            lines.append(f"â€¢ {it['component']}: {STATUS_WORD[it['status']]} â€” {it['reason']}")
        for f in fields:
            if get_value(p, f) is None:
                needs.append(need(f, "To check your vehicle against this requirement", False))
        if any(r == "brake_fluid_renewal_interval" for r in wanted):
            it = by.get("brake_fluid_renewal_interval")
            if it:
                lines = [f"â€¢ Brake fluid: {STATUS_WORD[it['status']]} â€” {it['reason']}"] + ([f"  History: {it['history']}."] if it.get("history") else [])
        if lines:
            out["vehicle_answer"] = f"For your {vehicle_label(p)}:\n" + "\n".join(lines)
    return out


TROUBLE_RULES = {"grinding": (["front_pad_min_lining", "rear_pad_min_lining", "front_disc_min_thickness", "rear_disc_min_thickness"],
                              ["measurements.front_pad_lining_mm", "measurements.rear_pad_lining_mm", "measurements.front_disc_thickness_mm", "measurements.rear_disc_thickness_mm"]),
                 "squeal_noise": (["handbrake_pad_min_lining", "rear_pad_min_lining", "handbrake_cable_adjustment"],
                                  ["measurements.handbrake_pad_lining_mm", "measurements.handbrake_lever_clicks"]),
                 "vibration": (["front_disc_min_thickness", "rear_disc_min_thickness", "front_disc_runout", "rear_disc_runout"],
                               ["measurements.front_disc_thickness_mm", "measurements.rear_disc_thickness_mm", "measurements.front_disc_runout_um"]),
                 "handbrake": (["handbrake_pad_min_lining", "handbrake_cable_adjustment"], ["measurements.handbrake_pad_lining_mm", "measurements.handbrake_lever_clicks"])}


def troubleshooting_layer(categories: list[str], p: VehicleProfile, engine: RecommendationEngine, today: date | None = None) -> dict[str, Any]:
    by = {i["rule_id"]: i for i in engine.evaluate(p, today)["recommendations"]}
    rids, flds, seen = [], [], set()
    for c in categories:
        r, f = TROUBLE_RULES.get(c, ([], []))
        rids += [x for x in r if x not in seen]; seen.update(r); flds += f
    checks = [by[r] for r in rids if r in by and not (by[r]["status"] == "INSUFFICIENT_INFORMATION" and by[r]["requirement_established"])]
    needs = [need(f, "To compare your vehicle with the manual's limit for this symptom", False) for f in dict.fromkeys(flds) if get_value(p, f) is None]
    return {"vehicle_summary": vehicle_label(p), "vehicle_checks": checks, "needs_information": needs}


def maintenance_prerequisites(p: VehicleProfile) -> list[dict[str, Any]]:
    """Blocking information request when there is nothing to personalise a recommendation from."""
    has_hist = any(get_value(p, f) for f in ("last_service_date", "last_service_mileage_km", "last_brake_fluid_date", "last_brake_pad_date", "last_brake_disc_date")) or bool(p.service_history)
    has_meas = any(v is not None for v in p.measurements.model_dump().values())
    if has_hist or has_meas:
        return []
    return [need("last_service_date", "No service history is recorded", True), need("last_brake_fluid_date", "No replacement history is recorded", True),
            need("measurements.front_disc_thickness_mm", "No brake measurements are recorded", True), need("measurements.front_pad_lining_mm", "No brake measurements are recorded", True)]


def optional_followups(p: VehicleProfile) -> list[dict[str, Any]]:
    keys = ["last_service_date", "last_service_mileage_km", "last_brake_fluid_date", "last_brake_pad_date", "last_brake_disc_date",
            "measurements.front_disc_thickness_mm", "measurements.rear_disc_thickness_mm", "measurements.front_pad_lining_mm",
            "measurements.rear_pad_lining_mm", "measurements.handbrake_pad_lining_mm"]
    return [need(k, "Adding this lets the engine replace an 'insufficient information' result with a real assessment", False) for k in keys if get_value(p, k) is None]
