"""Table extraction.

PyMuPDF's find_tables() is used only as a cross-check: on this manual it merges rows and swallows neighbouring
warning boxes. Tables are therefore rebuilt from text geometry (column-aware visual lines, font weight/size),
which preserves headers, row/column relationships, units and numeric values.

Three table families are recognised:
  * specification tables   (Specifications / Torque Figures / Brake discs / Brake pads / Oils-Greases)
  * Repair Operation Time  (ROT) code tables
  * maintenance schedule tables (x / - marks per service column) - only present if the schedule pages are ingested
Every table gets a reliability verdict; anything that could not be verified against the page text is flagged.
"""
from __future__ import annotations

import re
from typing import Any

from .pdf_extractor import PageData, VLine

GROUP_HEADERS = {"oils/greases", "brake discs", "brake pads", "torque figures"}
CODE_RE = re.compile(r"^\d{2,3}[.\-]\d{2}[.\-][A-Z]{2}$")
SIDE_RE = re.compile(r"^(Right|Left|RH|LH|LHD|RHD)$")
NUM = r"\d+(?:\.\d+)?"
BRAKE_WORDS = ("brake", "handbrake", "caliper", "pad ", "disc", "clutch fluid")


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w.<>%/+\-Â°Î¼]", " ", s.lower())).strip()


def parse_value(text: str, col_unit: str | None = None) -> dict[str, Any]:
    t = re.sub(r"\s+", " ", text).strip()
    out: dict[str, Any] = {"text": t, "number": None, "number_max": None, "unit": None, "comparator": None,
                           "tolerance": None, "qualifier": None}
    m = re.match(rf"^(?P<cmp>[<>]=?|â‰¤|â‰¥)?\s*(?P<n>{NUM})(?:\s*-\s*(?P<n2>{NUM}))?\s*(?P<u>mm|Î¼m|um|Nm\.?)?\s*(?P<rest>.*)$", t)
    if not m:
        return out
    out["comparator"] = m.group("cmp")
    out["number"] = float(m.group("n"))
    if m.group("n2"):
        out["number_max"] = float(m.group("n2"))
    unit = m.group("u")
    rest = (m.group("rest") or "").strip()
    tol = re.match(rf"^\(\+/-\s*({NUM})\)$", rest)
    if tol:
        out["tolerance"] = float(tol.group(1)); rest = ""
    out["unit"] = (unit.rstrip(".").replace("um", "Î¼m") if unit else None) or col_unit
    out["qualifier"] = rest or None
    return out


def _col_unit(header: str) -> str | None:
    h = header.lower()
    if h.startswith("nm"): return "Nm"
    if h.startswith("lb"): return "lb ft"
    return None


def _region_lines(page: PageData, col: int, start_idx: int, lines: list[VLine]) -> list[VLine]:
    out: list[VLine] = []
    for ln in lines[start_idx:]:
        t = ln.text.strip()
        if ln.size >= 13.5 or t.startswith("Repair Operation Time") or re.match(r"^\d+(\.\d+)?\.\s", t) or ln.red \
                or t.lower() in {"warning", "caution", "removal", "installation"} or ln.italic:
            break
        out.append(ln)
    return out


def _build_spec_rows(region: list[VLine]) -> tuple[list[dict[str, Any]], list[str]]:
    rows: list[dict[str, Any]] = []
    warnings: list[str] = []
    group: str | None = None
    col_head: str | None = None
    units: list[str | None] = []
    label_x: float | None = None
    for ln in region:
        cells = ln.cells
        t = ln.text.strip()
        if label_x is None:
            label_x = cells[0].x0
        if len(cells) == 1 and ln.bold and t.lower() in GROUP_HEADERS:
            group, col_head, units, label_x = t, None, [], cells[0].x0
            continue
        if len(cells) == 1 and ln.bold and cells[0].x0 > (label_x or 0) + 20 and not rows_has_open(rows, ln):
            col_head = t
            continue
        if len(cells) >= 2 and cells[0].text.lower() == "description":
            units = [_col_unit(c.text) for c in cells[1:]]
            continue
        if len(cells) == 1 and rows:
            prev = rows[-1]
            if cells[0].x0 <= (label_x or 0) + 3:
                prev["label"] += " " + t
            else:
                prev["cells"][-1] += " " + t
            continue
        if len(cells) >= 2:
            label_less = cells[0].x0 > (label_x or 0) + 20
            vals = [c.text for c in cells] if label_less else [c.text for c in cells[1:]]
            rows.append({"group": group, "column_header": col_head, "label": "" if label_less else cells[0].text,
                         "cells": vals, "units": units[:], "flags": ["label_not_printed"] if label_less else []})
            if label_less:
                warnings.append(f"Row with values {vals} has no printed label (manual layout); needs manual verification")
            continue
        if len(cells) == 1 and not rows:
            continue
    # finalise
    final = []
    for r in rows:
        if len(r["units"]) == 2 and len(r["cells"]) == 1:
            m = re.match(rf"^(.+?Â°)\s+({NUM}\s*\+.+)$", r["cells"][0])
            if m:
                r["cells"] = [m.group(1), m.group(2)]
        vals = []
        for i, c in enumerate(r["cells"]):
            u = r["units"][i] if i < len(r["units"]) else None
            vals.append(parse_value(c, u))
        r["values"] = vals
        r["label"] = re.sub(r"\s+", " ", r["label"]).strip()
        final.append(r)
    return final, warnings


def rows_has_open(rows: list[dict[str, Any]], ln: VLine) -> bool:
    return False


def _spec_tables(page: PageData, meta: dict[str, Any]) -> list[dict[str, Any]]:
    tables: list[dict[str, Any]] = []
    for col in (0, 1):
        lines = sorted([l for l in page.lines if l.col == col], key=lambda l: l.y0)
        i = 0
        while i < len(lines):
            ln = lines[i]
            t = ln.text.strip()
            is_heading = ln.size >= 15.5 and t == "Specifications"
            is_group = ln.bold and ln.size < 13.5 and len(ln.cells) == 1 and t.lower() in GROUP_HEADERS
            if is_heading or is_group:
                start = i + 1 if is_heading else i
                region = _region_lines(page, col, start, lines)
                if region:
                    rows, warns = _build_spec_rows(region)
                    # diagram call-outs such as "17 Nm." are annotation text, not table rows
                    clean = []
                    for r in rows:
                        if not r["label"] and all(re.match(rf"^{NUM}\s*Nm\.?$", c) for c in r["cells"]):
                            warns.append(f"Diagram annotation {r['cells']} ignored (diagram content NOT PROCESSED)")
                            continue
                        clean.append(r)
                    if clean:
                        tables.append({"table_type": "specification", "col": col, "rows": clean, "warnings": warns,
                                       "y0": region[0].y0, "y1": region[-1].y1, "x0": min(l.x0 for l in region),
                                       "x1": max(l.x1 for l in region)})
                    i = start + len(region)
                    continue
            i += 1
    # merge: a 'Specifications' heading region followed by its own group headers is one region already;
    # drop tables that are strict sub-regions (same page/col, started by a group header inside an earlier region)
    tables.sort(key=lambda t: (t["col"], t["y0"]))
    merged: list[dict[str, Any]] = []
    for t in tables:
        if merged and merged[-1]["col"] == t["col"] and t["y0"] < merged[-1]["y1"] + 1:
            continue
        merged.append(t)
    return merged


def _rot_tables(page: PageData) -> list[dict[str, Any]]:
    tables: list[dict[str, Any]] = []
    for col in (0, 1):
        lines = sorted([l for l in page.lines if l.col == col], key=lambda l: l.y0)
        for i, ln in enumerate(lines):
            if not ln.text.strip().startswith("Repair Operation Time"):
                continue
            rows: list[dict[str, Any]] = []
            label_x = None
            last = ln
            for nxt in lines[i + 1:]:
                t = nxt.text.strip()
                if nxt.size > 10.8 or nxt.red or t.lower().startswith(("warning", "caution", "note", "place an")) or nxt.italic \
                        or re.match(r"^\d+\.\s", t):
                    break
                cells = [c.text for c in nxt.cells]
                if cells and cells[0].lower() == "item":
                    label_x = nxt.cells[0].x0
                    continue
                code = next((c for c in cells if CODE_RE.match(c)), None)
                if code:
                    side = next((c for c in cells if SIDE_RE.match(c)), None)
                    label = " ".join(c for c in cells if c != code and c != side)
                    rows.append({"label": label, "side": side, "code": code, "flags": []})
                    last = nxt
                elif rows and len(cells) == 1 and nxt.bold:
                    rows[-1]["label"] += " " + cells[0]
                    last = nxt
                elif not rows and cells and cells[0].lower() == "code":
                    continue
                else:
                    break
            if rows:
                ctx: list[str] = []
                prev_y1 = -99.0
                for hl in lines[:i]:
                    if 13.5 <= hl.size < 15.5:
                        txt = hl.text.strip()
                        if ctx and hl.y0 - prev_y1 < 6:
                            ctx[-1] = ctx[-1] + ("" if ctx[-1].endswith("-") else " ") + txt
                        else:
                            ctx.append(txt)
                        prev_y1 = hl.y1
                for r in rows:
                    r["label"] = re.sub(r"\s+", " ", r["label"]).strip()
                    if not re.match(r"^\d{2}\.\d{2}\.[A-Z]{2}$", r["code"]):
                        r["flags"].append(f"code_format_anomaly:{r['code']}")
                tables.append({"table_type": "repair_operation_time", "col": col, "rows": rows, "warnings": [],
                               "context_heading": ctx[-1] if ctx else None,
                               "y0": ln.y0, "y1": last.y1, "x0": ln.x0, "x1": ln.x1})
    return tables


def _schedule_tables(page: PageData, meta: dict[str, Any]) -> list[dict[str, Any]]:
    """Maintenance schedule rows: three x/- mark cells + description, or an 'Every ...' interval cell + description."""
    lines = sorted(page.lines, key=lambda l: (l.col, l.y0))
    cols: list[dict[str, Any]] = []
    heads = [l for l in lines if all(re.search(r"(mls|km|months?)$", c.text) for c in l.cells) and len(l.cells) == 3]
    if len(heads) >= 3:
        for k in range(3):
            cols.append({"miles": int(re.sub(r"\D", "", heads[0].cells[k].text)), "km": int(re.sub(r"\D", "", heads[1].cells[k].text)),
                         "months": int(re.sub(r"\D", "", heads[2].cells[k].text))})
    rows: list[dict[str, Any]] = []
    prev_desc_x = None
    pending: tuple[list[bool], float] | None = None     # marks-only line waiting for its description line
    for ln in lines:
        cells = [c.text for c in ln.cells]
        if pending and len(cells) == 1 and cells[0] not in {"x", "-"} and abs(ln.y0 - pending[1]) < 8 and ln.cells[0].x0 > 150:
            rows.append({"marks": pending[0], "interval": None, "description": cells[0], "flags": ["marks_and_text_on_separate_lines"]})
            prev_desc_x = ln.cells[0].x0
            pending = None
            continue
        pending = None
        if len(cells) == 3 and all(c in {"x", "-"} for c in cells):
            pending = ([c == "x" for c in cells], ln.y0)
            continue
        if len(cells) >= 4 and all(c in {"x", "-"} for c in cells[:3]):
            rows.append({"marks": [c == "x" for c in cells[:3]], "interval": None, "description": " ".join(cells[3:]), "flags": []})
            prev_desc_x = ln.cells[3].x0
        elif len(cells) >= 2 and re.match(r"^Every\b", cells[0]):
            rows.append({"marks": None, "interval": cells[0], "description": " ".join(cells[1:]), "flags": []})
            prev_desc_x = ln.cells[1].x0
        elif rows and len(cells) == 1 and prev_desc_x is not None and abs(ln.cells[0].x0 - prev_desc_x) < 3 and not ln.bold:
            rows[-1]["description"] += " " + cells[0]
        elif len(cells) == 1 and re.match(r"^\(?[\d,]+\s*(km|miles)", cells[0]) :
            pass
    rows = [r for r in rows if any(w in r["description"].lower() for w in ("brake", "handbrake"))]
    if not rows:
        return []
    return [{"table_type": "maintenance_schedule", "col": 0, "rows": rows, "warnings": [], "service_columns": cols,
             "y0": 0, "y1": 0, "x0": 0, "x1": 0}]


def extract_tables(page: PageData, meta: dict[str, Any]) -> list[dict[str, Any]]:
    found = _spec_tables(page, meta) + _rot_tables(page) + _schedule_tables(page, meta)
    text_norm = norm(page.text)
    out: list[dict[str, Any]] = []
    for n, t in enumerate(found, start=1):
        t["table_id"] = f"T{page.pdf_page:02d}-{n}"
        t["pdf_page"] = page.pdf_page
        t["printed_page"] = meta["printed_page"]
        t["section"] = meta["section"]
        t["subsystem"] = meta["subsystem"] or ("Maintenance Schedules" if t["table_type"] == "maintenance_schedule" else None)
        t["document_version"] = meta["document_version"]
        # verification: every printed value must be findable in the page text
        misses = []
        for r in t["rows"]:
            parts = r.get("cells") or [r.get("code", ""), r.get("description", "")]
            for c in parts:
                if c and norm(c)[:25] not in text_norm:
                    misses.append(c)
        if misses:
            t["warnings"].append(f"{len(misses)} cell value(s) not found verbatim in page text: {misses[:3]}")
        t["reliability"] = "verify" if (t["warnings"] and any("not found" in w or "no printed label" in w for w in t["warnings"])) else "ok"
        t["find_tables_cross_check"] = {"pymupdf_tables_on_page": page.n_raw_tables}
        out.append(t)
    return out


def table_to_text(t: dict[str, Any]) -> str:
    """Readable text that keeps headers, rows, values and units together (used for table chunks)."""
    head = f"Table {t['table_id']} ({t['table_type'].replace('_', ' ')}) - {t.get('subsystem') or ''}, printed page {t.get('printed_page')}"
    lines = [head]
    if t["table_type"] == "specification":
        cur = None
        for r in t["rows"]:
            if r["group"] != cur:
                cur = r["group"]; lines.append(f"[{cur or 'Specifications'}]")
            vals = []
            for v, u in zip(r["values"], r["units"] + [None] * len(r["values"])):
                vals.append(v["text"] + (f" {u}" if u and v["unit"] == u and u not in v["text"] else ""))
            ch = f" ({r['column_header']})" if r.get("column_header") else ""
            lines.append(f"{r['label'] or '(label not printed)'}{ch}: " + " | ".join(vals))
    elif t["table_type"] == "repair_operation_time":
        for r in t["rows"]:
            ctx = f" [under heading: {t['context_heading']}]" if t.get("context_heading") else ""
            lines.append(f"{r['label']}{' ' + r['side'] if r['side'] else ''}{ctx}: repair operation code {r['code']}")
    else:
        cols = t.get("service_columns") or []
        for r in t["rows"]:
            if r["marks"]:
                due = [f"{c['miles']} miles / {c['km']} km / {c['months']} months" for c, m in zip(cols, r["marks"]) if m]
                lines.append(f"{r['description']}: performed at " + ("; ".join(due) if due else "(none)"))
            else:
                lines.append(f"{r['description']}: {r['interval']}")
    return "\n".join(lines)
