"""Structured knowledge extraction.

Everything here is derived from what was actually extracted from the PDF (tables, steps, warnings, paragraphs).
Nothing is hard-coded as a manual fact. Each fact keeps: exact extracted information, section, printed page,
PDF page, content type and the supporting source text / table.

Fact kinds: specification | repair_operation_code | safety_warning | procedure_note | procedure_step |
            troubleshooting_statement | informational | maintenance_interval
"""
from __future__ import annotations

import re
from typing import Any

from ..config import VEHICLE_NAME

AXLE = {"Front Disc Brake": "front", "Rear Disc Brakes": "rear", "Hand Brake": "handbrake",
        "Brake Actuation System": "actuation", "Power Brake System": "power_brake",
        "Anti-lock Braking System (ABS)": "abs", "Maintenance Schedules": "schedule"}

APPLIES_TO = {"vehicle": VEHICLE_NAME,
              "basis": "user-declared; the 'V8 Vantage' header logo is an image (NOT PROCESSED) and no model year/variant is stated in the extractable text",
              "variant": None, "model_year": None}

REPLACEMENT_RE = re.compile(r"\b(always (install|replace|use)|install a new|fit new|new (bolts|caliper|brake pad wear sensor|o-ring)|"
                            r"replace .* in axle sets|discard|install new)\b", re.I)
INSPECTION_RE = re.compile(r"^(check|ensure|make sure|inspect|do a check|verify)\b", re.I)
ADJUST_RE = re.compile(r"\bclicks?\b|\badjust(ed|ment)?\b", re.I)
TROUBLE_RE = re.compile(r"\b(squeal|noise|warning (lamp|light)|illuminat\w*|fault|malfunction|overflow|binding|lock-?up|"
                        r"corrosion|major leak|fail(ure)?|can break|performance of the brakes|decrease)\b", re.I)
INTERVAL_RE = re.compile(r"\b(every|each|per)\b[^.]{0,40}\b(km|miles?|mls|months?|years?)\b|\b\d[\d,]*\s*(km|miles|mls|months?|years?)\b", re.I)
CAUSE_PATTERNS = [
    re.compile(r"^if (?P<c>.+?), (?P<e>.+?)\.?$", re.I),
    re.compile(r"^(?P<c>.+?) (?:can|may|will) (?:cause|affect|decrease|lead to) (?P<e>.+?)\.?$", re.I),
]
COMPONENT_WORDS = [("handbrake", "handbrake"), ("hand brake", "handbrake"), ("parking brake", "handbrake"), ("pad", "brake pad"),
                   ("disc", "brake disc"), ("caliper", "brake caliper"), ("hose", "brake hose"), ("fluid", "brake fluid"),
                   ("abs", "ABS"), ("dsc", "DSC"), ("booster", "brake booster"), ("master cylinder", "master cylinder"),
                   ("reservoir", "brake fluid reservoir"), ("pedal", "brake pedal"), ("bleed", "brake bleeding")]


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def guess_component(text: str) -> str | None:
    t = text.lower()
    for w, c in COMPONENT_WORDS:
        if w in t:
            return c
    return None


def spec_key(axle: str, group: str | None, label: str) -> tuple[str, str]:
    g, l = (group or "").lower(), label.lower()
    if g == "brake discs":
        if "initial" in l: return f"{axle}.disc_initial_thickness", f"{axle} brake disc"
        if "min" in l: return f"{axle}.disc_min_thickness", f"{axle} brake disc"
        if "runout" in l: return f"{axle}.disc_runout_max", f"{axle} brake disc"
    if g == "brake pads":
        comp = "handbrake pad" if axle == "handbrake" else f"{axle} brake pad"
        if "new pad" in l: return f"{axle}.pad_new_thickness", comp
        if "minimum lining" in l: return f"{axle}.pad_min_lining_thickness", comp
    if g == "oils/greases" and "brake fluid" in l:
        return f"{axle}.brake_fluid_specification", "brake fluid"
    if g == "torque figures":
        return f"{axle}.torque_{slug(label)}", f"{axle} fasteners (torque)"
    return f"{axle}.{slug(label)}", label


def _src(meta: dict[str, Any], source_document: str) -> dict[str, Any]:
    return {"subsystem": meta["subsystem"], "section": meta["section"], "printed_page": meta["printed_page"],
            "pdf_page": meta["pdf_page"], "original_pdf_page": None, "document_version": meta["document_version"],
            "source_document": source_document}


def _spec_facts(table: dict[str, Any], meta: dict[str, Any], source_document: str) -> list[dict[str, Any]]:
    facts = []
    axle = AXLE.get(table.get("subsystem") or "", slug(table.get("subsystem") or "unknown"))
    for r in table["rows"]:
        label = r["label"] or "(label not printed)"
        vals = r["values"]
        if not vals:
            continue
        key, comp = spec_key(axle, r["group"], r["label"] or "unlabelled")
        primary = vals[0]
        flags = list(r.get("flags", []))
        if primary["number"] is not None and primary["unit"] is None and key.split(".")[1].startswith(("disc_", "pad_")):
            flags.append("unit_not_printed")
        if r.get("column_header") and r["column_header"].lower() not in ("front", "rear"):
            flags.append(f"column_header:{r['column_header']}")
        facts.append({
            "kind": "specification", "parameter_key": key, "component": comp, "parameter": label, "group": r["group"],
            "value_text": " | ".join(v["text"] for v in vals), "value": primary["number"], "value_max": primary["number_max"],
            "unit": primary["unit"], "comparator": primary["comparator"], "qualifier": primary["qualifier"],
            "tolerance": primary["tolerance"],
            "alt_values": [{"text": v["text"], "unit": v["unit"]} for v in vals[1:]],
            "applies_to": APPLIES_TO, "table_id": table["table_id"],
            "source_text": f"{label}: " + " | ".join(v["text"] for v in vals), "content_type": "specification",
            "flags": flags, **_src(meta, source_document)})
    return facts


def _rot_facts(table: dict[str, Any], meta: dict[str, Any], source_document: str) -> list[dict[str, Any]]:
    out = []
    for r in table["rows"]:
        out.append({"kind": "repair_operation_code", "component": guess_component(r["label"]), "parameter": r["label"],
                    "side": r["side"], "code": r["code"], "context_heading": table.get("context_heading"),
                    "value_text": r["code"], "applies_to": APPLIES_TO, "table_id": table["table_id"],
                    "source_text": f"{r['label']} {r['side'] or ''} {r['code']}".replace("  ", " ").strip(),
                    "content_type": "repair_code", "flags": list(r["flags"]), **_src(meta, source_document)})
    return out


def _schedule_facts(table: dict[str, Any], meta: dict[str, Any], source_document: str) -> list[dict[str, Any]]:
    out = []
    cols = table.get("service_columns") or []
    for r in table["rows"]:
        out.append({"kind": "maintenance_interval", "component": guess_component(r["description"]), "parameter": r["description"],
                    "marks": r["marks"], "interval": r["interval"], "service_columns": cols, "applies_to": APPLIES_TO,
                    "table_id": table["table_id"], "value_text": r["interval"] or "x/- per service column",
                    "source_text": r["description"], "content_type": "schedule", "flags": list(r["flags"]),
                    **_src(meta, source_document)})
    return out


def parse_cause_effect(sentence: str) -> tuple[str | None, str | None]:
    s = sentence.strip().rstrip(".")
    for pat in CAUSE_PATTERNS:
        m = pat.match(s)
        if m:
            return m.group("c").strip(), m.group("e").strip()
    return None, None


def _split_sentences(text: str) -> list[str]:
    return [s.strip(" â€¢") for s in re.split(r"(?<=[.!?])\s+|\s*â€¢\s*", text) if s and s.strip(" â€¢")]


def _text_facts(blocks: list[dict[str, Any]], meta: dict[str, Any], source_document: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(kind: str, text: str, tags: list[str], block: dict[str, Any], ctype: str) -> None:
        key = re.sub(r"\W+", " ", text.lower()).strip()
        if key in seen:
            return
        seen.add(key)
        cause = effect = None
        if "troubleshooting" in tags:
            for snt in _split_sentences(text):
                cause, effect = parse_cause_effect(snt)
                if cause:
                    break
        out.append({"kind": kind, "component": guess_component(text), "parameter": None, "tags": tags, "cause": cause,
                    "effect": effect, "value_text": None, "applies_to": APPLIES_TO, "table_id": None,
                    "heading": " > ".join(block["heading_path"]), "source_text": text, "content_type": ctype, "flags": [],
                    **_src(meta, source_document)})

    for b in blocks:
        t = b["text"]
        if b["type"] in ("warning", "caution"):
            body = re.sub(r"^(WARNING|CAUTION)\s*", "", t, flags=re.I).strip()
            tags = ["safety"]
            if REPLACEMENT_RE.search(body): tags.append("replacement")
            if TROUBLE_RE.search(body): tags.append("troubleshooting")
            add("safety_warning", body, tags, b, "warning")
        elif b["type"] == "note":
            tags = []
            if REPLACEMENT_RE.search(t): tags.append("replacement")
            if TROUBLE_RE.search(t): tags.append("troubleshooting")
            if INSPECTION_RE.search(t): tags.append("inspection")
            for snt in _split_sentences(t):
                st = [x for x, rx in (("replacement", REPLACEMENT_RE), ("troubleshooting", TROUBLE_RE), ("inspection", INSPECTION_RE)) if rx.search(snt)]
                add("procedure_note", snt, st or ["note"], b, "procedure_note")
        elif b["type"] == "step":
            body = re.sub(r"^\d{1,2}(\.\d{1,2})?\.?\s+", "", t)
            tags = []
            if INSPECTION_RE.search(body): tags.append("inspection")
            if ADJUST_RE.search(body): tags.append("adjustment")
            if REPLACEMENT_RE.search(body): tags.append("replacement")
            if TROUBLE_RE.search(body) and not re.match(r"^(remove|install|connect|disconnect|fit)\b", body, re.I):
                tags.append("troubleshooting")
            if tags:
                add("procedure_step", body, tags, b, "procedure")
        elif b["type"] == "paragraph":
            for snt in _split_sentences(t):
                tags = []
                if TROUBLE_RE.search(snt): tags.append("troubleshooting")
                if tags:
                    add("troubleshooting_statement", snt, tags, b, "description")
                elif len(snt.split()) >= 5 and not b["heading_path"][-1:] == ["Contents"]:
                    add("description", snt, ["description"], b, "description")
    return out


def _flag_cross_page_inconsistencies(facts: list[dict[str, Any]]) -> list[str]:
    """Same parameter printed with a different unit on different pages -> flag, never silently 'fix'."""
    warnings = []
    by_param: dict[str, list[dict[str, Any]]] = {}
    for f in facts:
        if f["kind"] == "specification" and f["value"] is not None:
            by_param.setdefault(f["parameter_key"].split(".", 1)[1], []).append(f)
    for param, fs in by_param.items():
        units = {f["unit"] for f in fs if f["unit"]}
        if len(units) > 1:
            for f in fs:
                f["flags"].append("unit_inconsistent_across_pages")
            w = f"'{param}' is printed with different units across pages: " + ", ".join(
                f"{f['parameter_key'].split('.')[0]} p.{f['printed_page']}: {f['unit'] or 'no unit'}" for f in fs)
            warnings.append(w)
    return warnings


def extract_knowledge(page_results: list[dict[str, Any]], source_document: str) -> dict[str, Any]:
    """page_results: [{"meta":..., "tables":[...], "blocks":[...]}]"""
    facts: list[dict[str, Any]] = []
    interval_mentions: list[dict[str, Any]] = []
    for pr in page_results:
        meta = pr["meta"]
        for t in pr["tables"]:
            if t["table_type"] == "specification":
                facts += _spec_facts(t, meta, source_document)
            elif t["table_type"] == "repair_operation_time":
                facts += _rot_facts(t, meta, source_document)
            elif t["table_type"] == "maintenance_schedule":
                facts += _schedule_facts(t, meta, source_document)
        facts += _text_facts(pr["blocks"], meta, source_document)
        for b in pr["blocks"]:
            if b["type"] != "heading" and INTERVAL_RE.search(b["text"]):
                interval_mentions.append({"printed_page": meta["printed_page"], "pdf_page": meta["pdf_page"], "text": b["text"][:200]})
    warnings = _flag_cross_page_inconsistencies(facts)
    for i, f in enumerate(sorted(facts, key=lambda f: (f["pdf_page"], f["kind"])), start=1):
        f["fact_id"] = f"F{i:03d}"
    schedule_rows = [f for f in facts if f["kind"] == "maintenance_interval"]
    gaps = []
    if not schedule_rows:
        gaps.append({"code": "NO_MAINTENANCE_SCHEDULE",
                     "text": "No maintenance-schedule table (service columns with x/- marks, or 'Every N km/years' rows for brake items) "
                             "was found in the ingested PDF. Brake fluid renewal intervals, pad inspection intervals and hose inspection "
                             "intervals are therefore NOT established by the uploaded manual."})
    if not interval_mentions:
        gaps.append({"code": "NO_INTERVAL_TEXT", "text": "No distance/time interval wording (every N km/miles/months/years) occurs in the ingested text."})
    return {"facts": facts, "gaps": gaps, "warnings": warnings, "interval_mentions": interval_mentions,
            "schedule_found": bool(schedule_rows),
            "service_columns": (schedule_rows[0]["service_columns"] if schedule_rows else [])}


def facts_to_chunks(facts: list[dict[str, Any]], vehicle: str, system: str) -> list[dict[str, Any]]:
    """Short self-contained 'fact chunks' (value+unit+parameter+source together) for precise retrieval."""
    chunks = []
    for f in facts:
        if f["kind"] == "specification":
            unit = f"{f['unit']}" if f["unit"] else "(unit not printed)"
            cmp_ = f["comparator"] or ""
            qual = f" {f['qualifier']}" if f["qualifier"] else ""
            val = f["value_text"].split(" | ")[0]
            where = f"{f['subsystem']} - {f['group'] or 'specifications'}"
            text = (f"{where}: {f['parameter']} = {val}"
                    + (f" (alt: {', '.join(a['text'] + ' ' + (a['unit'] or '') for a in f['alt_values'])})" if f["alt_values"] else "")
                    + f". [{f['component']}; {f['parameter_key']}; unit: {unit}{'; ' + cmp_ + ' limit' if cmp_ else ''}]{qual}")
            ctype = "specification"
        elif f["kind"] == "repair_operation_code":
            text = (f"{f['subsystem']} repair operation time (ROT) code {f['code']}: {f['parameter']}"
                    f"{' ' + f['side'] if f['side'] else ''}" + (f" (under: {f['context_heading']})" if f.get("context_heading") else ""))
            ctype = "repair_code"
        elif f["kind"] == "maintenance_interval":
            cols = f.get("service_columns") or []
            if f["marks"]:
                due = [f"{c['miles']} miles / {c['km']} km / {c['months']} months" for c, m in zip(cols, f["marks"]) if m]
                text = f"Maintenance schedule: {f['parameter']} - performed at " + ("; ".join(due) if due else "none of the listed service columns")
            else:
                text = f"Maintenance schedule: {f['parameter']} - {f['interval']}"
            ctype = "schedule"
        elif f["kind"] == "description":
            text = f"{f['subsystem']} - description: {f['source_text']}"
            ctype = "description"
        elif f["kind"] in ("troubleshooting_statement", "safety_warning", "procedure_note", "procedure_step"):
            if "troubleshooting" not in f.get("tags", []) and f["kind"] != "procedure_step" and "replacement" not in f.get("tags", []):
                continue
            text = f"{f['subsystem']} - {f['kind'].replace('_', ' ')} ({', '.join(f.get('tags', []))}): {f['source_text']}"
            ctype = "troubleshooting" if "troubleshooting" in f.get("tags", []) else ("procedure_fact")
        else:
            continue
        chunks.append({"chunk_id": f"K-{f['fact_id']}", "vehicle": vehicle, "system": system, "subsystem": f["subsystem"],
                       "section": f["section"], "printed_page": f["printed_page"], "pdf_page": f["pdf_page"],
                       "original_pdf_page": None, "document_version": f["document_version"], "source_document": f["source_document"],
                       "content_type": ctype, "heading": f"fact: {f.get('parameter') or f['kind']}", "text": text,
                       "fact_id": f["fact_id"], "table_id": f.get("table_id"), "flags": list(f["flags"])})
    return chunks
