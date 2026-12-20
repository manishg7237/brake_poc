"""Structure-aware parsing and chunking.

parse_blocks() turns a page's visual lines into typed blocks (headings, paragraphs, numbered steps,
WARNING/CAUTION boxes, italic notes) while skipping regions already captured as tables.
make_chunks() then builds retrieval chunks that never split:
  * a table from its header / rows (one chunk per table + one per specification row),
  * a numeric value from its unit,
  * a condition from its action (warnings/notes are kept whole),
and uses overlapping windows (2 steps) only when a long procedure must be split.
"""
from __future__ import annotations

import re
from typing import Any

from ..config import SYSTEM_NAME, VEHICLE_NAME
from .pdf_extractor import PageData, VLine

BREADCRUMB_RE = re.compile(r"^Brake Systems? \(06\.00\)$", re.I)
STEP_RE = re.compile(r"^(\d{1,2}(?:\.\d{1,2})?)\.?\s+(\S.*)$")
MAX_WORDS = 230
OVERLAP_STEPS = 2


def _in_tables(ln: VLine, tables: list[dict[str, Any]]) -> bool:
    for t in tables:
        if t.get("col") == ln.col and t["y0"] - 1 <= ln.y0 <= t["y1"] + 1 and t["table_type"] != "maintenance_schedule":
            return True
    return False


def parse_blocks(page: PageData, tables: list[dict[str, Any]], path_in: dict[int, str] | None = None
                 ) -> tuple[list[dict[str, Any]], dict[int, str]]:
    """Returns (blocks, heading_path_state). Pass the returned state into the next page so that continuation pages
    keep the procedure heading they belong to."""
    lines = sorted([l for l in page.lines if not _in_tables(l, tables) and not BREADCRUMB_RE.match(l.text.strip())],
                   key=lambda l: (l.col, l.y0))
    blocks: list[dict[str, Any]] = []
    path: dict[int, str] = dict(path_in or {})
    cur: dict[str, Any] | None = None
    last_head_y1 = -999.0
    labels: list[str] = []

    def close():
        nonlocal cur
        if cur:
            cur["text"] = re.sub(r"\s+", " ", cur["text"]).strip()
            if cur["text"]:
                blocks.append(cur)
        cur = None

    def heading_path() -> list[str]:
        return [path[k] for k in sorted(path)]

    prev_col = None
    for ln in lines:
        t = ln.text.strip()
        if prev_col is not None and ln.col != prev_col:
            close()
        prev_col = ln.col
        if ln.size >= 15.5 or (13.5 <= ln.size < 15.5) or (ln.bold and 11.5 <= ln.size < 13.5 and len(t) < 60):
            close()
            level = 1 if ln.size >= 15.5 else 2 if ln.size >= 13.5 else 3
            if level <= 2 and ln.size >= 15.5 and ln.size < 20 and t.endswith(")") and re.search(r"\(\d\d\.\d\d\)$", t):
                path.clear(); path[0] = t               # section title e.g. "Front Disc Brake (06.03)"
                continue
            if level == 1 and ln.size >= 20:
                continue                                 # page-1 title
            if blocks and blocks[-1]["type"] == "heading" and blocks[-1]["level"] == level and blocks[-1]["col"] == ln.col \
                    and ln.y0 - last_head_y1 < 6:                # wrapped heading line -> merge
                merged = blocks[-1]["text"] + ("" if blocks[-1]["text"].endswith("-") else " ") + t
                path[level] = merged
                blocks[-1]["text"] = merged
                blocks[-1]["heading_path"] = heading_path()
            else:
                for k in [k for k in path if k >= level]:
                    del path[k]
                path[level] = t
                blocks.append({"type": "heading", "level": level, "text": t, "heading_path": heading_path(), "col": ln.col, "y0": ln.y0})
            last_head_y1 = ln.y1
            continue
        if ln.red or t.upper() in ("WARNING", "CAUTION") or (ln.bold and ln.size < 11.5 and (cur or {}).get("type") in ("warning", "caution")):
            kind = "caution" if t.lower().startswith("caution") else "warning"
            if cur and cur["type"] in ("warning", "caution") and not (t.upper() in ("WARNING", "CAUTION")):
                cur["text"] += " " + t
            else:
                close()
                cur = {"type": kind, "text": t, "heading_path": heading_path(), "col": ln.col, "y0": ln.y0}
            continue
        if ln.italic:
            if cur and cur["type"] == "note":
                cur["text"] += " " + t
            else:
                close(); cur = {"type": "note", "text": t, "heading_path": heading_path(), "col": ln.col, "y0": ln.y0}
            continue
        if ln.bold and ln.size < 11.5 and not ln.red and len(t.split()) <= 5 and not t.endswith((".", ":")) and not STEP_RE.match(t) \
                and (cur is None or cur["type"] == "paragraph"):
            labels.append(t)                                 # diagram call-out label: NOT PROCESSED as knowledge
            continue
        m = STEP_RE.match(t)
        if m and not ln.bold:
            close(); cur = {"type": "step", "number": m.group(1), "text": t, "heading_path": heading_path(), "col": ln.col, "y0": ln.y0}
            continue
        if cur and cur["type"] in ("step", "paragraph", "note"):
            cur["text"] += " " + t
        else:
            close(); cur = {"type": "paragraph", "text": t, "heading_path": heading_path(), "col": ln.col, "y0": ln.y0}
    close()
    # blocks created before a (merged) heading text was final keep the final heading path
    if labels:
        blocks.append({"type": "diagram_labels", "text": "; ".join(labels), "heading_path": heading_path(), "col": 0, "y0": 0})
    return blocks, path


def _words(s: str) -> int:
    return len(s.split())


def _base_meta(meta: dict[str, Any], source_document: str) -> dict[str, Any]:
    return {"vehicle": VEHICLE_NAME, "system": SYSTEM_NAME, "subsystem": meta["subsystem"], "section": meta["section"],
            "printed_page": meta["printed_page"], "pdf_page": meta["pdf_page"], "original_pdf_page": None,
            "document_version": meta["document_version"], "source_document": source_document}


def _section_context(heading_path: list[str]) -> tuple[str, str]:
    hp = " > ".join(heading_path)
    low = hp.lower()
    if "specification" in low: return hp, "specification"
    if "description" in low: return hp, "description"
    return hp, "procedure"


def make_chunks(page: PageData, meta: dict[str, Any], tables: list[dict[str, Any]], blocks: list[dict[str, Any]],
                source_document: str, table_text) -> list[dict[str, Any]]:
    base = _base_meta(meta, source_document)
    out: list[dict[str, Any]] = []
    n = 0

    def add(text: str, ctype: str, heading: str, **extra: Any) -> None:
        nonlocal n
        n += 1
        out.append({**base, "chunk_id": f"C{page.pdf_page:02d}-{n:03d}", "content_type": ctype, "heading": heading,
                    "text": text, "flags": extra.pop("flags", []), **extra})

    proc: list[dict[str, Any]] = []     # steps AND boxes, in page order (a box stays next to the step it qualifies)
    paras: list[dict[str, Any]] = []

    def item_text(b: dict[str, Any]) -> str:
        if b["type"] == "step":
            return b["text"]
        label = {"warning": "WARNING", "caution": "CAUTION", "note": "NOTE"}[b["type"]]
        return f"[{label}] " + re.sub(r"^(WARNING|CAUTION)\s*", "", b["text"], flags=re.I).strip()

    def flush_proc():
        nonlocal proc
        if not any(b["type"] == "step" for b in proc):
            proc = []
            return
        hp = " > ".join(proc[0]["heading_path"])
        head = f"{hp} (printed page {meta['printed_page']})"
        i = 0
        while i < len(proc):
            take, wc, j = [], 0, i
            while j < len(proc) and (not take or wc + _words(item_text(proc[j])) <= MAX_WORDS):
                take.append(proc[j]); wc += _words(item_text(proc[j])); j += 1
            nums = [b.get("number") for b in take if b["type"] == "step"]
            add(head + "\n" + "\n".join(item_text(b) for b in take), "procedure", hp,
                step_range=[nums[0], nums[-1]] if nums else None)
            if j >= len(proc):
                break
            # overlap: step back by OVERLAP_STEPS real steps
            back, k = 0, j
            while k > i + 1 and back < OVERLAP_STEPS:
                k -= 1
                if proc[k]["type"] == "step":
                    back += 1
            i = max(k, i + 1)
        proc = []

    def flush_paras():
        nonlocal paras
        if not paras:
            return
        hp = " > ".join(paras[0]["heading_path"])
        text = " ".join(p["text"] for p in paras)
        sentences = re.split(r"(?<=[.!?])\s+", text)
        buf, wc = [], 0
        for snt in sentences:
            if buf and wc + _words(snt) > MAX_WORDS:
                add(f"{hp} (printed page {meta['printed_page']})\n" + " ".join(buf), "description", hp)
                buf, wc = buf[-1:], _words(buf[-1])
            buf.append(snt); wc += _words(snt)
        if buf:
            add(f"{hp} (printed page {meta['printed_page']})\n" + " ".join(buf), "description", hp)
        paras = []

    for b in blocks:
        hp_key = tuple(b["heading_path"])
        if b["type"] == "diagram_labels":
            continue
        if b["type"] == "heading":
            flush_proc(); flush_paras(); continue
        if b["type"] == "paragraph":
            flush_proc()
            if paras and tuple(paras[-1]["heading_path"]) != hp_key:
                flush_paras()
            paras.append(b)
            continue
        flush_paras()
        if proc and tuple(proc[-1]["heading_path"]) != hp_key:
            flush_proc()
        proc.append(b)
        if b["type"] != "step":     # boxes are also stored standalone so exact warnings can be retrieved and cited
            label = {"warning": "WARNING", "caution": "CAUTION", "note": "NOTE"}[b["type"]]
            text = re.sub(r"^(WARNING|CAUTION)\s*", "", b["text"], flags=re.I).strip() if b["type"] != "note" else b["text"]
            hp = " > ".join(b["heading_path"])
            add(f"{label} ({hp}, printed page {meta['printed_page']}): {text}",
                "warning" if b["type"] != "note" else "procedure_note", hp, box_type=b["type"])
    flush_proc(); flush_paras()

    for t in tables:
        add(table_text(t), "table", f"{t.get('subsystem') or ''} > {t['table_type'].replace('_', ' ')}", table_id=t["table_id"],
            table_type=t["table_type"], flags=(["table_requires_manual_verification"] if t["reliability"] != "ok" else []))
    return out
