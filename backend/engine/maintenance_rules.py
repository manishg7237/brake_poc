"""Structured maintenance rules, built from the facts extracted from the manual.

Rule values (limits, clicks, intervals) are *read from extracted facts*; if a fact is not present the rule is
marked established=False and the engine reports 'not established by the uploaded manual' instead of guessing.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from .citations import make_citation


@dataclass
class Rule:
    rule_id: str
    component: str
    rule_type: str                      # limit | inspection_reference | interval | gap
    requirement: str
    established: bool
    measurement_field: str | None = None
    limit_kind: str | None = None       # min | max
    threshold: float | None = None
    unit: str | None = None
    mileage_trigger_km: float | None = None
    time_trigger_months: float | None = None
    service_marks: list[bool] | None = None
    service_columns: list[dict[str, Any]] = field(default_factory=list)
    history_field: str | None = None
    inspection_condition: str | None = None
    replacement_condition: str | None = None
    applicable_vehicle: dict[str, Any] = field(default_factory=dict)
    source: dict[str, Any] | None = None
    assumptions: list[str] = field(default_factory=list)
    evidence_query: str = ""
    fact_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


LIMITS = [
    # parameter_key, rule_id, component, measurement_field, limit_kind, evidence_query
    ("front.disc_min_thickness", "front_disc_min_thickness", "Front brake disc", "front_disc_thickness_mm", "min", "front brake disc minimum thickness"),
    ("rear.disc_min_thickness", "rear_disc_min_thickness", "Rear brake disc", "rear_disc_thickness_mm", "min", "rear brake disc minimum thickness"),
    ("front.pad_min_lining_thickness", "front_pad_min_lining", "Front brake pads", "front_pad_lining_mm", "min", "front brake pad minimum lining thickness"),
    ("rear.pad_min_lining_thickness", "rear_pad_min_lining", "Rear brake pads", "rear_pad_lining_mm", "min", "rear brake pad minimum lining thickness"),
    ("handbrake.pad_min_lining_thickness", "handbrake_pad_min_lining", "Handbrake pads", "handbrake_pad_lining_mm", "min", "handbrake pad minimum lining thickness"),
    ("front.disc_runout_max", "front_disc_runout", "Front brake disc runout", "front_disc_runout_um", "max", "front brake disc runout"),
    ("rear.disc_runout_max", "rear_disc_runout", "Rear brake disc runout", "rear_disc_runout_um", "max", "rear brake disc runout"),
]

GAPS = [
    ("brake_fluid_renewal_interval", "Brake fluid", r"renew.*brake.*fluid|brake.*fluid.*renew", "last_brake_fluid_date",
     "Brake fluid renewal interval", "brake fluid renew interval"),
    ("service_pad_inspection_interval", "Brake pads", r"brake pads", "last_service_date",
     "Service brake pad inspection / replacement interval", "inspect brake pads wear"),
    ("brake_hose_inspection_interval", "Brake hoses, pipes and unions", r"hoses", "last_service_date",
     "Brake hose / pipe / union inspection interval", "inspect brake hoses pipes unions"),
    ("brake_disc_replacement_interval", "Brake discs", r"^$", "last_brake_disc_date",
     "Brake disc replacement mileage / time interval", "brake disc replacement interval"),
]


def _f(facts: list[dict[str, Any]], key: str) -> dict[str, Any] | None:
    return next((f for f in facts if f["kind"] == "specification" and f["parameter_key"] == key and f["value"] is not None), None)


def _src(f: dict[str, Any]) -> dict[str, Any]:
    return make_citation(f, cid=f.get("fact_id"))


def build_rules(knowledge: dict[str, Any]) -> list[Rule]:
    facts = knowledge["facts"]
    rules: list[Rule] = []
    for key, rid, comp, field_, kind, q in LIMITS:
        f = _f(facts, key)
        if not f:
            rules.append(Rule(rid, comp, "gap", f"No value for '{key}' was extracted from the manual.", False, measurement_field=field_, evidence_query=q))
            continue
        assumptions = []
        if "unit_not_printed" in f["flags"]:
            assumptions.append(f"The manual prints no unit for this value on printed page {f['printed_page']}; millimetres are assumed "
                               "(the front brake page prints the same parameter in mm). Verify against the original manual.")
        if "unit_inconsistent_across_pages" in f["flags"] and f["unit"] != "Î¼m" and "runout" in key:
            assumptions.append(f"Printed page {f['printed_page']} prints this runout limit in '{f['unit']}' while the front brake page prints Î¼m; "
                               "Î¼m is assumed (a 70 mm runout limit would be physically implausible). Verify against the original manual.")
        unit = "Î¼m" if "runout" in key else ("mm" if (f["unit"] is None or f["unit"] == "mm") else f["unit"])
        cmpd = f["comparator"]
        req = (f"{comp}: minimum {'lining' if 'pad' in key else 'thickness'} {f['value']:g} {unit}" if kind == "min"
               else f"{comp}: must be {cmpd or '<'}{f['value']:g} {unit} ({f.get('qualifier') or ''})".strip())
        rules.append(Rule(rid, comp, "limit", req, True, measurement_field=field_, limit_kind=kind, threshold=f["value"], unit=unit,
                          inspection_condition="Measure and compare with the printed limit",
                          replacement_condition=("Replace when at or below the printed minimum" if kind == "min" else None),
                          applicable_vehicle=f["applies_to"], source=_src(f), assumptions=assumptions, evidence_query=q, fact_id=f["fact_id"]))
    # handbrake cable adjustment (inspection reference)
    for f in facts:
        if f["kind"] == "procedure_step" and "adjustment" in f.get("tags", []) and re.search(r"\b(\d+) clicks?\b", f["source_text"]):
            n = int(re.search(r"\b(\d+) clicks?\b", f["source_text"]).group(1))
            rules.append(Rule("handbrake_cable_adjustment", "Handbrake cable", "inspection_reference",
                              f"Handbrake cable adjusted to achieve {n} clicks at the lever", True, measurement_field="handbrake_lever_clicks",
                              limit_kind="exact", threshold=float(n), unit="clicks",
                              inspection_condition="Check handbrake is not binding; warning light off when lever released",
                              applicable_vehicle=f["applies_to"], source=_src(f), evidence_query="handbrake cable adjust clicks at lever",
                              fact_id=f["fact_id"]))
            break
    # intervals from schedule facts (only exist if schedule pages were ingested)
    sched = [f for f in facts if f["kind"] == "maintenance_interval" and f["component"]]
    matched_gaps: set[str] = set()
    for f in sched:
        desc = f["parameter"].lower()
        iv = f.get("interval") or ""
        months = None
        m = re.search(r"every\s+(\d+)\s+year", iv, re.I)
        if m:
            months = int(m.group(1)) * 12
        if "fluid" in desc and "renew" in desc and months:
            rules.append(Rule("brake_fluid_renewal_interval", "Brake fluid", "interval", f"{f['parameter']} - {iv}", True,
                              time_trigger_months=months, history_field="last_brake_fluid_date", applicable_vehicle=f["applies_to"],
                              source=_src(f), evidence_query="brake fluid renew interval", fact_id=f["fact_id"]))
            matched_gaps.add("brake_fluid_renewal_interval")
        elif f["marks"]:
            cols = f["service_columns"]
            marked = [c for c, mk in zip(cols, f["marks"]) if mk]
            if not marked:
                continue
            first = marked[0]
            rid = "sched_" + re.sub(r"[^a-z0-9]+", "_", desc)[:40].strip("_")
            repl = re.search(r"replace if (\d+)% worn", desc)
            rules.append(Rule(rid, f["component"].title(), "interval", f"{f['parameter']} (at {', '.join(str(c['km']) + ' km' for c in marked)} services)", True,
                              mileage_trigger_km=first["km"], time_trigger_months=first["months"], service_marks=f["marks"],
                              service_columns=cols, history_field="last_service_date",
                              inspection_condition=f["parameter"],
                              replacement_condition=(f"Replace if {repl.group(1)}% worn" if repl else None),
                              applicable_vehicle=f["applies_to"], source=_src(f), evidence_query=f["parameter"], fact_id=f["fact_id"],
                              assumptions=["The schedule lists three service columns; whether the pattern repeats beyond the last column is "
                                           "not stated on the schedule page. The first marked column is used as the interval."]))
            if "pad" in desc: matched_gaps.add("service_pad_inspection_interval")
            if "hose" in desc: matched_gaps.add("brake_hose_inspection_interval")
    for rid, comp, rx, hist, title, q in GAPS:
        if rid not in matched_gaps:
            rules.append(Rule(rid, comp, "gap", f"{title}: NOT established by the uploaded manual (no maintenance schedule found in the ingested pages).",
                              False, history_field=hist, evidence_query=q))
    return rules
