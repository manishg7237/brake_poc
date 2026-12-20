"""Deterministic brake maintenance evaluation. No LLM is involved in deciding any status.

Statuses: URGENT_PROFESSIONAL_INSPECTION | DUE | INSPECTION_REQUIRED | UPCOMING | INSUFFICIENT_INFORMATION | NOT_DUE
Every item separates: manufacturer requirement  /  vehicle data considered  /  assumptions  /  missing information.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Callable

from .citations import make_citation
from .vehicle_profile import VehicleProfile, check_applicability

PRIORITY = {"URGENT_PROFESSIONAL_INSPECTION": 1, "DUE": 2, "INSPECTION_REQUIRED": 3, "UPCOMING": 4,
            "INSUFFICIENT_INFORMATION": 5, "NOT_DUE": 6}
MEAS_LABEL = {"front_disc_thickness_mm": "front disc thickness", "rear_disc_thickness_mm": "rear disc thickness",
              "front_pad_lining_mm": "front pad lining", "rear_pad_lining_mm": "rear pad lining",
              "handbrake_pad_lining_mm": "handbrake pad lining", "front_disc_runout_um": "front disc runout",
              "rear_disc_runout_um": "rear disc runout", "handbrake_lever_clicks": "handbrake lever clicks"}
SAFETY_SYMPTOMS = ("warning light", "warning lamp", "pedal", "pull", "grind", "leak", "fluid loss", "vibrat", "no brake", "soft", "spongy")
URGENT_NOTE = ("Safety-critical component: arrange inspection by a qualified technician before further driving. "
               "(Application safety guidance - the manual itself only states the limit.)")


def months_between(d: date, today: date) -> float:
    return (today - d).days / 30.4375


class RecommendationEngine:
    def __init__(self, rules: list[dict[str, Any]], searcher, upcoming_days: int = 60, upcoming_km: int = 1000,
                 facts: list[dict[str, Any]] | None = None):
        self.rules, self.searcher = rules, searcher
        self.upcoming_days, self.upcoming_km = upcoming_days, upcoming_km
        self.facts = facts or []

    # ---------------------------------------------------------------- evidence
    def _citations(self, rule: dict[str, Any]) -> tuple[list[dict[str, Any]], bool]:
        cits, confirmed = [], False
        if rule.get("source"):
            cits.append({**rule["source"], "citation_id": rule["source"].get("fact_id")})
        if self.searcher is not None and rule.get("evidence_query"):
            for h in self.searcher.search(rule["evidence_query"], k=5, auto_boost=True):
                ch = h["chunk"]
                if rule.get("source") and ch.get("pdf_page") == rule["source"]["pdf_page"] and ch["chunk_id"] != rule["source"].get("chunk_id"):
                    cits.append(make_citation(ch)); confirmed = True
                    break
        return cits, confirmed

    def _item(self, rule: dict[str, Any], status: str, reason: str, action: str, *, measurement: str | None = None,
              history: str | None = None, vehicle_info: list[str] | None = None, missing: list[str] | None = None,
              assumptions: list[str] | None = None, safety: str | None = None) -> dict[str, Any]:
        cits, confirmed = self._citations(rule)
        return {"rule_id": rule["rule_id"], "component": rule["component"], "status": status, "priority": PRIORITY[status],
                "manufacturer_requirement": rule["requirement"], "requirement_established": rule["established"],
                "vehicle_information_considered": vehicle_info or [], "current_measurement": measurement,
                "history": history, "reason": reason, "recommended_action": action,
                "missing_information": missing or [], "assumptions": (rule.get("assumptions") or []) + (assumptions or []),
                "safety_note": safety, "citations": cits, "retrieval_confirmed": confirmed,
                "basis": "manufacturer_requirement" if rule["established"] else "not_established_by_manual"}

    # ---------------------------------------------------------------- limits
    def _limit(self, r: dict[str, Any], p: VehicleProfile) -> dict[str, Any]:
        field = r["measurement_field"]
        v = getattr(p.measurements, field, None)
        label = MEAS_LABEL.get(field, field)
        hist_field = {"front_disc_thickness_mm": "last_brake_disc_date", "rear_disc_thickness_mm": "last_brake_disc_date",
                      "front_pad_lining_mm": "last_brake_pad_date", "rear_pad_lining_mm": "last_brake_pad_date",
                      "handbrake_pad_lining_mm": "last_brake_pad_date"}.get(field)
        hdate = getattr(p, hist_field, None) if hist_field else None
        hist = (f"Last replaced {hdate.isoformat()}. The manual states no replacement interval, so this alone does not make anything due."
                if hdate else None)
        if not r["established"]:
            return self._item(r, "INSUFFICIENT_INFORMATION", "The limit could not be extracted from the uploaded manual.",
                              "Consult the manufacturer's documentation.", missing=["manufacturer limit"])
        if v is None:
            return self._item(r, "INSUFFICIENT_INFORMATION",
                              f"No {label} measurement was supplied, so the printed limit cannot be applied.",
                              f"Measure the {label} and compare with {r['threshold']:g} {r['unit']}.", history=hist,
                              missing=[f"{label} measurement ({r['unit']})"])
        meas = f"{v:g} {r['unit']}"
        info = [f"measured {label}: {meas}"]
        thr = r["threshold"]
        if r["limit_kind"] == "min":
            if v < thr:
                return self._item(r, "URGENT_PROFESSIONAL_INSPECTION",
                                  f"Measured {meas} is below the manufacturer minimum of {thr:g} {r['unit']} (by {thr - v:.2f}).",
                                  "Have a qualified technician verify the measurement and replace per the manual before further driving.",
                                  measurement=meas, history=hist, vehicle_info=info, safety=URGENT_NOTE)
            if v == thr:
                return self._item(r, "DUE", f"Measured {meas} is exactly at the manufacturer minimum of {thr:g} {r['unit']}; no wear margin remains.",
                                  "Replace at this service (qualified technician to confirm).", measurement=meas, history=hist, vehicle_info=info)
            return self._item(r, "NOT_DUE", f"Measured {meas} is above the manufacturer minimum of {thr:g} {r['unit']} (margin {v - thr:.2f}). "
                              "The manual gives no other replacement trigger for this component on the ingested pages.",
                              "No replacement required on the basis of this measurement; re-measure at the next inspection.",
                              measurement=meas, history=hist, vehicle_info=info)
        # runout: limit is an upper bound ("<70")
        if v >= thr:
            return self._item(r, "INSPECTION_REQUIRED", f"Measured runout {meas} is not less than the printed limit of {thr:g} {r['unit']}.",
                              "Technician to investigate. The manual states the limit but not the corrective action on the ingested pages.",
                              measurement=meas, history=hist, vehicle_info=info)
        return self._item(r, "NOT_DUE", f"Measured runout {meas} is within the printed limit (<{thr:g} {r['unit']}).",
                          "No action required on the basis of this measurement.", measurement=meas, history=hist, vehicle_info=info)

    def _clicks(self, r: dict[str, Any], p: VehicleProfile) -> dict[str, Any]:
        v = p.measurements.handbrake_lever_clicks
        if v is None:
            return self._item(r, "INSUFFICIENT_INFORMATION", "Lever clicks were not supplied.", "Count clicks at the lever during handbrake adjustment check.",
                              missing=["handbrake lever clicks"])
        if int(v) != int(r["threshold"]):
            return self._item(r, "INSPECTION_REQUIRED", f"{v} clicks measured; the adjustment procedure specifies {int(r['threshold'])} clicks.",
                              "Technician to inspect and adjust the handbrake cable per the manual procedure (06.05.DC).", measurement=f"{v} clicks",
                              vehicle_info=[f"measured clicks: {v}"])
        return self._item(r, "NOT_DUE", f"{v} clicks matches the specified {int(r['threshold'])}.", "No adjustment indicated by this check.",
                          measurement=f"{v} clicks", vehicle_info=[f"measured clicks: {v}"])

    # ---------------------------------------------------------------- intervals / gaps
    def _interval(self, r: dict[str, Any], p: VehicleProfile, today: date) -> dict[str, Any]:
        hist_field = r.get("history_field")
        d = getattr(p, hist_field, None) if hist_field else None
        km_trig, mo_trig = r.get("mileage_trigger_km"), r.get("time_trigger_months")
        info = [f"{hist_field}: {d.isoformat() if d else 'unknown'}"]
        if r["rule_type"] == "interval" and not r.get("service_marks"):      # pure time interval (e.g. every 2 years)
            if d is None:
                return self._item(r, "INSUFFICIENT_INFORMATION", "No date of the last event was supplied.",
                                  "Verify service records; do not assume the item was missed.", vehicle_info=info, missing=[hist_field])
            el = months_between(d, today)
            if el >= mo_trig:
                return self._item(r, "DUE", f"Last done {d.isoformat()} ({el:.0f} months ago); manual interval is {mo_trig:g} months.",
                                  "Perform per the manual.", history=f"{d.isoformat()}", vehicle_info=info)
            if mo_trig - el <= self.upcoming_days / 30.4375:
                return self._item(r, "UPCOMING", f"{mo_trig - el:.1f} months remain of the {mo_trig:g}-month interval.", "Plan the service.",
                                  history=d.isoformat(), vehicle_info=info, assumptions=[f"'Upcoming' window of {self.upcoming_days} days is an application setting, not a manufacturer value."])
            return self._item(r, "NOT_DUE", f"{el:.0f} of {mo_trig:g} months elapsed.", "No action yet.", history=d.isoformat(), vehicle_info=info)
        # service-column rule
        km_since = (p.mileage_km - p.last_service_mileage_km) if (p.mileage_km is not None and p.last_service_mileage_km is not None) else None
        mo_since = months_between(p.last_service_date, today) if p.last_service_date else None
        info = [f"mileage: {p.mileage_km if p.mileage_km is not None else 'unknown'} km",
                f"last service: {p.last_service_date.isoformat() if p.last_service_date else 'unknown'} @ {p.last_service_mileage_km if p.last_service_mileage_km is not None else 'unknown'} km"]
        if km_since is None and mo_since is None:
            reached = (p.mileage_km is not None and p.mileage_km >= km_trig) or (p.manufacturing_year and (today.year - p.manufacturing_year) * 12 >= mo_trig)
            if reached:
                return self._item(r, "INSPECTION_REQUIRED", "Service history is unknown and the vehicle has passed the first listed service point.",
                                  "Verify service records or perform this check; do not assume it was missed.", vehicle_info=info,
                                  missing=["last service date", "last service mileage"])
            return self._item(r, "NOT_DUE", "The vehicle has not yet reached the first listed service point.", "No action yet.", vehicle_info=info)
        due = (km_since is not None and km_since >= km_trig) or (mo_since is not None and mo_since >= mo_trig)
        soon = (km_since is not None and km_trig - km_since <= self.upcoming_km) or (mo_since is not None and mo_trig - mo_since <= self.upcoming_days / 30.4375)
        if due:
            return self._item(r, "DUE", f"Interval reached ({km_since if km_since is not None else '?'} km / {f'{mo_since:.0f}' if mo_since is not None else '?'} months since last service; "
                              f"schedule {km_trig:g} km / {mo_trig:g} months).", f"Perform: {r['inspection_condition']}", vehicle_info=info)
        if soon:
            return self._item(r, "UPCOMING", "Interval approaching.", f"Plan: {r['inspection_condition']}", vehicle_info=info,
                              assumptions=["'Upcoming' windows are application settings, not manufacturer values."])
        return self._item(r, "NOT_DUE", "Interval not yet reached based on the supplied history.", "No action yet.", vehicle_info=info)

    def _gap(self, r: dict[str, Any], p: VehicleProfile) -> dict[str, Any]:
        d = getattr(p, r["history_field"], None) if r.get("history_field") else None
        hist = None
        if d:
            hist = f"Last event {d.isoformat()} ({months_between(d, date.today()):.0f} months ago)"
        extra = ""
        if r["rule_id"] == "brake_fluid_renewal_interval":
            extra = " The manual does state that brake fluid is hygroscopic and that water in the fluid can affect brake performance and cause corrosion (see citations)."
        c = self._item(r, "INSUFFICIENT_INFORMATION",
                       "The uploaded manual does not establish an interval for this item, so it cannot be classed as due or overdue." + extra,
                       "Check the manufacturer's maintenance schedule (not part of the uploaded pages). No replacement is recommended on the basis of this manual.",
                       history=hist, missing=["manufacturer maintenance schedule"])
        if r["rule_id"] == "brake_fluid_renewal_interval" and self.searcher is not None:
            for h in self.searcher.search("brake fluid hygroscopic absorb water vapour performance corrosion", k=2, content_types=["warning"]):
                c["citations"].append(make_citation(h["chunk"]))
        return c

    # ---------------------------------------------------------------- main
    def evaluate(self, p: VehicleProfile, today: date | None = None) -> dict[str, Any]:
        today = today or date.today()
        app = check_applicability(p)
        items: list[dict[str, Any]] = []
        if not app["supported"]:
            return {"evaluated_on": today.isoformat(), "applicability": app, "recommendations": [], "summary": {
                "overall_status": "INSUFFICIENT_INFORMATION", "counts": {}, "headline": app["notes"][0]}, "context_notes": [],
                    "missing_information": []}
        for r in self.rules:
            if r["rule_type"] == "limit":
                items.append(self._limit(r, p))
            elif r["rule_type"] == "inspection_reference":
                items.append(self._clicks(r, p))
            elif r["rule_type"] == "interval":
                items.append(self._interval(r, p, today))
            else:
                items.append(self._gap(r, p))
        # symptoms
        if p.symptoms:
            urgent = any(k in p.symptoms.lower() for k in SAFETY_SYMPTOMS)
            items.append({"rule_id": "reported_symptoms", "component": "Reported symptoms", "status": "URGENT_PROFESSIONAL_INSPECTION" if urgent else "INSPECTION_REQUIRED",
                          "priority": 1 if urgent else 3, "manufacturer_requirement": "See the Troubleshooting tab for manual-supported information.",
                          "requirement_established": False, "vehicle_information_considered": [f"reported symptoms: {p.symptoms}"],
                          "current_measurement": None, "history": None, "reason": "A brake-related symptom was reported; the manual's maintenance rules cannot diagnose it.",
                          "recommended_action": "Qualified technician inspection; use the Troubleshooting tab for manual-supported references.",
                          "missing_information": [], "assumptions": [], "safety_note": URGENT_NOTE if urgent else None, "citations": [],
                          "retrieval_confirmed": False, "basis": "application_safety_guidance"})
        items.sort(key=lambda i: (i["priority"], i["component"]))
        counts: dict[str, int] = {}
        for i in items:
            counts[i["status"]] = counts.get(i["status"], 0) + 1
        overall = min((i["status"] for i in items), key=lambda s: PRIORITY[s]) if items else "INSUFFICIENT_INFORMATION"
        missing = sorted({m for i in items for m in i["missing_information"]})
        ctx = []
        if p.driver_usage or p.usage_type or p.previous_owners is not None or p.driving_conditions:
            ctx.append("Ownership/usage context was recorded (" + ", ".join(x for x in [
                f"{p.previous_owners} previous owner(s)" if p.previous_owners is not None else "", f"{p.driver_usage} driver(s)" if p.driver_usage else "",
                p.usage_type or "", p.driving_conditions or ""] if x) + "). The manual does not vary any brake requirement by ownership or usage, "
                "so this context did not change any recommendation.")
        headline = ", ".join(f"{n} {s.replace('_', ' ').lower()}" for s, n in sorted(counts.items(), key=lambda kv: PRIORITY[kv[0]]))
        return {"evaluated_on": today.isoformat(), "applicability": app, "recommendations": items,
                "summary": {"overall_status": overall, "counts": counts, "headline": headline}, "context_notes": ctx,
                "missing_information": missing}
