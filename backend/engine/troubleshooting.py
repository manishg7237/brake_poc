"""Evidence-based troubleshooting. A 'possible cause' is reported ONLY when a manual sentence states a cause/effect
relationship for that symptom. Related limits/inspections are listed separately and labelled as references, not diagnoses."""
from __future__ import annotations

import re
from typing import Any

from .citations import make_citation

SYMPTOMS: dict[str, dict[str, Any]] = {
    "squeal_noise": {"label": "Squeal / squeak from brakes", "match": r"squeak|squeal|screech|whistl|chirp", "cause_re": r"squeal",
                     "queries": ["squeal rear brakes handbrake pads binding", "brake squeal noise"], "specs": ["handbrake.pad_min_lining_thickness", "rear.pad_min_lining_thickness", "front.pad_min_lining_thickness"],
                     "steps": r"binding|fully released|adjust", "safety": False,
                     "gap": "The manual states one cause of rear-brake squeal (binding handbrake pads). It lists no other causes of brake noise."},
    "grinding": {"label": "Grinding noise during braking", "match": r"grind|scrap|metal", "cause_re": r"grind",
                 "queries": ["brake pad minimum lining thickness wear sensor", "brake disc minimum thickness"], "specs": ["front.pad_min_lining_thickness", "rear.pad_min_lining_thickness", "front.disc_min_thickness", "rear.disc_min_thickness"],
                 "steps": r"wear sensor", "safety": True,
                 "gap": "The ingested manual pages do not list causes of grinding noise. The pad and disc limits below are measurement references only."},
    "pedal_feel": {"label": "Unusual brake pedal feel", "match": r"pedal|spongy|soft|hard pedal|low pedal|long pedal|travel", "cause_re": r"spongy|soft pedal|pedal (feel|travel)",
                   "related_re": r"operate the foot brake pedal|pump the foot brake|contains water|performance of the brakes",
                   "queries": ["brake pedal operate before driving pistons", "brake fluid water brake performance"], "specs": [],
                   "steps": r"pedal|bleed", "safety": True,
                   "gap": "The manual gives no causes for abnormal pedal feel. It does state that the pedal must be operated 2-3 times after brake work to close the pad/disc gap, and that water-contaminated fluid can affect brake performance."},
    "warning_light": {"label": "Brake warning light", "match": r"warning (light|lamp)|dashboard light|abs light|brake light|dsc|fault", "cause_re": r"warning (lamp|light)|illuminat|fault",
                      "queries": ["brake warning lamp illuminated low brake fluid", "ABS FAULT warning light", "handbrake warning lamp"], "specs": [],
                      "steps": r"warning light", "safety": True,
                      "gap": "The manual describes when certain lamps/messages appear (handbrake applied, low fluid level, ABS/DSC faults) but does not provide a fault-finding procedure."},
    "pulling": {"label": "Vehicle pulling to one side when braking", "match": r"pull|drift|veer", "cause_re": r"\bpull(s|ing)? to\b|drift",
                "related_re": r"alignment line|brake hose is twisted",
                "queries": ["brake hose alignment twisted fail"], "specs": [], "steps": r"alignment", "safety": True,
                "gap": "The manual does not describe pulling during braking. The only loosely related statement concerns brake-hose alignment when a hose is fitted; it is not stated as a cause of pulling."},
    "vibration": {"label": "Brake vibration / judder", "match": r"vibrat|judder|shudder|pulsat|shake", "cause_re": r"vibrat|judder",
                  "queries": ["brake disc runout limit", "brake disc minimum thickness"], "specs": ["front.disc_runout_max", "rear.disc_runout_max", "front.disc_min_thickness", "rear.disc_min_thickness"],
                  "steps": r"disc", "safety": True,
                  "gap": "The manual does not state causes of brake vibration. Disc runout and minimum-thickness limits exist and are listed as inspection references only."},
    "fluid_leak": {"label": "Brake fluid leak / low fluid", "match": r"leak|fluid loss|low fluid|fluid level", "cause_re": r"low brake fluid", "related_re": r"overflow",
                   "queries": ["low brake fluid warning lamp message", "brake fluid reservoir overflow retract pistons"], "specs": [],
                   "steps": r"fluid|seal|plug", "safety": True,
                   "gap": "The manual describes the low-fluid warning lamp/message but gives no leak-diagnosis procedure."},
    "handbrake": {"label": "Handbrake not holding / excessive lever travel", "match": r"hand ?brake|parking brake|lever travel", "cause_re": r"handbrake|cable|binding",
                  "queries": ["handbrake cable adjust clicks lever", "handbrake pads wear compensated automatically cable stretch"], "specs": ["handbrake.pad_min_lining_thickness"],
                  "steps": r"adjust|clicks|binding|fully released", "safety": False,
                  "gap": "The manual states that cable stretch is compensated by the cable adjusters and gives the adjustment target (4 clicks); it does not list handbrake fault causes."},
}
SAFETY_TEXT = ("Do not continue driving if braking performance is affected. Arrange inspection by a qualified technician. "
               "(Application safety guidance - not manufacturer text.)")


class TroubleshootingAssistant:
    def __init__(self, searcher, facts: list[dict[str, Any]]):
        self.searcher, self.facts = searcher, facts

    def classify(self, text: str) -> list[str]:
        t = text.lower()
        return [k for k, v in SYMPTOMS.items() if re.search(v["match"], t)]

    def ask(self, symptom_text: str) -> dict[str, Any]:
        cats = self.classify(symptom_text)
        causes, guidance, refs, gaps, cits = [], [], [], [], []
        seen: set[str] = set()
        evidence_hits: list[dict[str, Any]] = []
        safety = any(SYMPTOMS[c]["safety"] for c in cats)

        def cite(rec: dict[str, Any]) -> int:
            key = rec.get("fact_id") or rec.get("chunk_id")
            for i, c in enumerate(cits):
                if (c.get("fact_id") or c.get("chunk_id")) == key:
                    return i
            c = make_citation(rec, cid=f"E{len(cits) + 1}")
            cits.append(c)
            return len(cits) - 1

        for cat in cats:
            spec = SYMPTOMS[cat]
            for q in spec["queries"] + [symptom_text]:
                evidence_hits += self.searcher.search(q, k=4)
            # (1) manual statements of cause/effect for this symptom
            for f in self.facts:
                if f["kind"] not in ("troubleshooting_statement", "procedure_note", "safety_warning"):
                    continue
                if "troubleshooting" not in f.get("tags", []) or not re.search(spec["cause_re"], f["source_text"], re.I):
                    continue
                if f["source_text"] in seen:
                    continue
                seen.add(f["source_text"])
                causes.append({"symptom": spec["label"], "statement": f["source_text"], "cause": f.get("cause"), "effect": f.get("effect"),
                               "has_explicit_cause": bool(f.get("cause")), "citation": cite(f)})
            # (2) inspection steps from the manual
            for f in self.facts:
                if f["kind"] == "procedure_step" and "inspection" in f.get("tags", []) and re.search(spec["steps"], f["source_text"], re.I) \
                        and f["source_text"] not in seen:
                    seen.add(f["source_text"])
                    guidance.append({"symptom": spec["label"], "text": f["source_text"], "citation": cite(f), "kind": "manual_inspection_step"})
            # (2b) loosely related manual statements - shown as references, never as causes
            if spec.get("related_re"):
                for f in self.facts:
                    if f["kind"] in ("safety_warning", "procedure_note", "troubleshooting_statement") and re.search(spec["related_re"], f["source_text"], re.I) \
                            and f["source_text"] not in seen:
                        seen.add(f["source_text"])
                        refs.append({"symptom": spec["label"], "text": f["source_text"], "citation": cite(f), "kind": "related_statement_not_a_stated_cause"})
            # (3) related measurement limits (references, NOT causes)
            for key in spec["specs"]:
                f = next((x for x in self.facts if x["kind"] == "specification" and x.get("parameter_key") == key), None)
                if f:
                    unit = f["unit"] or "(unit not printed)"
                    refs.append({"symptom": spec["label"], "text": f"{f['component']} - {f['parameter']}: {f['value_text'].split(' | ')[0]} {unit if f['unit'] is None or f['unit'] not in f['value_text'] else ''}".strip(),
                                 "citation": cite(f), "kind": "limit_reference_not_a_stated_cause"})
            if not any(c["symptom"] == spec["label"] and c["has_explicit_cause"] for c in causes):
                gaps.append({"symptom": spec["label"], "text": spec["gap"]})
        if not cats:
            gaps.append({"symptom": "unrecognised", "text": "The symptom could not be matched to a brake symptom category. Describe the noise, pedal feel, warning light or behaviour."})
        dedup = {}
        for h in evidence_hits:
            dedup.setdefault(h["chunk"]["chunk_id"], h)
        return {"symptom_text": symptom_text, "symptom_categories": [{"id": c, "label": SYMPTOMS[c]["label"]} for c in cats],
                "possible_causes": causes, "inspection_guidance": guidance, "related_references": refs, "not_established_by_manual": gaps,
                "safety_warnings": [SAFETY_TEXT] if safety else [], "citations": cits, "sufficient_evidence": bool(causes),
                "retrieval": {"evidence_chunks_considered": len(dedup), "engine": self.searcher.info()},
                "disclaimer": "Possible causes are listed only where the manual states them. Related limits are inspection references, not diagnoses."}
