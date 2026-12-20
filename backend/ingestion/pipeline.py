"""End-to-end ingestion: PDF -> pages -> tables -> chunks -> knowledge facts -> indexes -> verified extraction report."""
from __future__ import annotations

import collections
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import SYSTEM_NAME, VEHICLE_NAME, Settings
from ..database.db import Database, now_iso
from ..engine.maintenance_rules import build_rules
from ..retrieval.index_builder import build_indexes
from .chunker import make_chunks, parse_blocks
from .knowledge_extractor import extract_knowledge, facts_to_chunks
from .metadata_extractor import extract_page_metadata
from .pdf_extractor import extract_pages, file_sha256
from .table_extractor import extract_tables, table_to_text

log = logging.getLogger(__name__)
EXT_REF_RE = re.compile(r"\(see Workshop Manual procedure ([\d.]+[A-Z]{0,2})", re.I)


def list_source_pdfs(settings: Settings) -> list[Path]:
    return sorted(settings.source_dir.glob("*.pdf"))


def validate_pdf_file(path: Path, max_mb: int) -> None:
    if path.suffix.lower() != ".pdf":
        raise ValueError("Only .pdf files are accepted")
    if path.stat().st_size > max_mb * 1024 * 1024:
        raise ValueError(f"PDF larger than {max_mb} MB")
    with open(path, "rb") as f:
        if f.read(5) != b"%PDF-":
            raise ValueError("File is not a valid PDF (missing %PDF header)")


def _state_path(s: Settings) -> Path: return s.processed_dir / "ingestion_state.json"


def read_state(s: Settings) -> dict[str, Any] | None:
    p = _state_path(s)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def current_hashes(s: Settings) -> dict[str, str]:
    return {p.name: file_sha256(p) for p in list_source_pdfs(s)}


def needs_processing(s: Settings) -> bool:
    st = read_state(s)
    return not st or st.get("source_hashes") != current_hashes(s) or not (s.indexes_dir / "faiss.index").exists() and not (s.indexes_dir / "embeddings.npy").exists()


def run_ingestion(settings: Settings, db: Database, force: bool = False) -> dict[str, Any]:
    settings.ensure_dirs()
    started = now_iso()
    pdfs = list_source_pdfs(settings)
    if not pdfs:
        raise FileNotFoundError(f"No PDF found in {settings.source_dir}. Place the brake manual PDF there first.")
    for p in pdfs:
        validate_pdf_file(p, settings.max_upload_mb)
    if not force and not needs_processing(settings):
        st = read_state(settings)
        return {"status": "unchanged", "message": "Source PDF hash unchanged and indexes exist; nothing reprocessed.", **(st or {})}

    all_pages, all_tables, all_chunks, page_results = [], [], [], []
    source_docs = []
    for doc_idx, pdf in enumerate(pdfs):
        log.info("Extracting %s", pdf.name)
        pre = f"S{doc_idx}-" if doc_idx else ""      # namespace ids of additional documents
        pages = extract_pages(pdf)
        source_docs.append({"file": pdf.name, "sha256": file_sha256(pdf), "total_pages": len(pages)})
        path: dict[int, str] = {}
        prev_sub = None
        for pg in pages:
            meta = extract_page_metadata(pg)
            tables = extract_tables(pg, meta)
            for t in tables:
                t["table_id"] = pre + t["table_id"]
            if meta["subsystem"] != prev_sub:
                path = {}
            prev_sub = meta["subsystem"]
            blocks, path = parse_blocks(pg, tables, path)
            chunks = make_chunks(pg, meta, tables, blocks, pdf.name, table_to_text)
            for c in chunks:
                c["chunk_id"] = pre + c["chunk_id"]
                if (c.get("heading") or "").startswith("Contents"):
                    c["content_type"] = "contents"
            all_pages.append({"source_document": pdf.name, "meta": meta, "n_chars": pg.n_chars, "n_body_lines": len(pg.lines),
                              "n_images": pg.n_images, "n_diagram_text": len(pg.diagram_text), "n_pymupdf_tables": pg.n_raw_tables,
                              "text": pg.text, "diagram_text_sample": pg.diagram_text[:12]})
            all_tables += tables
            all_chunks += chunks
            page_results.append({"meta": meta, "tables": tables, "blocks": blocks, "source": pdf.name,
                                 "ext_refs": EXT_REF_RE.findall(" ".join(b["text"] for b in blocks))})
    knowledge: dict[str, Any] = {"facts": [], "gaps": [], "warnings": [], "interval_mentions": [], "schedule_found": False, "service_columns": []}
    for pdf in pdfs:
        k = extract_knowledge([r for r in page_results if r["source"] == pdf.name], pdf.name)
        knowledge["facts"] += k["facts"]; knowledge["warnings"] += k["warnings"]
        knowledge["interval_mentions"] += k["interval_mentions"]
        knowledge["schedule_found"] |= k["schedule_found"]
        knowledge["service_columns"] = knowledge["service_columns"] or k["service_columns"]
        knowledge["gaps"] += k["gaps"]
    if knowledge["schedule_found"]:
        knowledge["gaps"] = [g for g in knowledge["gaps"] if g["code"] != "NO_MAINTENANCE_SCHEDULE"]
    # make fact ids unique across documents
    for i, f in enumerate(sorted(knowledge["facts"], key=lambda f: (f["source_document"], f["pdf_page"], f["kind"])), 1):
        f["fact_id"] = f"F{i:03d}"
    all_chunks += facts_to_chunks(knowledge["facts"], VEHICLE_NAME, SYSTEM_NAME)
    rules = [r.to_dict() for r in build_rules(knowledge)]

    pdump = settings.processed_dir
    (pdump / "pages.json").write_text(json.dumps(all_pages, ensure_ascii=False, indent=1), encoding="utf-8")
    (pdump / "tables.json").write_text(json.dumps(all_tables, ensure_ascii=False, indent=1), encoding="utf-8")
    (pdump / "chunks.json").write_text(json.dumps(all_chunks, ensure_ascii=False, indent=1), encoding="utf-8")
    (pdump / "knowledge.json").write_text(json.dumps(knowledge, ensure_ascii=False, indent=1), encoding="utf-8")
    (pdump / "maintenance_rules.json").write_text(json.dumps(rules, ensure_ascii=False, indent=1), encoding="utf-8")

    index_meta = build_indexes(settings, db, all_chunks)
    report = build_report(source_docs, all_pages, all_tables, all_chunks, knowledge, rules, page_results, index_meta)
    (settings.extracted_dir / "extraction_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    (settings.extracted_dir / "extraction_report.md").write_text(report_markdown(report), encoding="utf-8")
    state = {"source_hashes": current_hashes(settings), "processed_at": now_iso(), "pages": len(all_pages), "chunks": len(all_chunks),
             "tables": len(all_tables), "facts": len(knowledge["facts"]), "rules": len(rules), "index": index_meta}
    _state_path(settings).write_text(json.dumps(state, indent=2), encoding="utf-8")
    db.log_ingestion(started, "completed", {k: state[k] for k in ("pages", "chunks", "tables", "facts", "rules")})
    return {"status": "completed", "message": "Ingestion completed.", **state}


# ----------------------------------------------------------------------------- report
def build_report(source_docs, pages, tables, chunks, knowledge, rules, page_results, index_meta) -> dict[str, Any]:
    facts = knowledge["facts"]
    per_page, verify, empty, with_tables, with_images = [], [], [], [], []
    tcount = collections.Counter(t["pdf_page"] for t in tables)
    ccount = collections.Counter(c["pdf_page"] for c in chunks)
    for p in pages:
        m = p["meta"]; reasons = []
        if p["n_body_lines"] == 0:
            empty.append(m["pdf_page"]); reasons.append("no body text (blank / watermark-only page)")
        if tcount[m["pdf_page"]]:
            with_tables.append(m["pdf_page"])
        if p["n_images"]:
            with_images.append(m["pdf_page"])
        if p["n_diagram_text"] > 20:
            reasons.append(f"{p['n_diagram_text']} diagram annotation text items (wiring/callout labels) NOT PROCESSED as knowledge")
        for t in [t for t in tables if t["pdf_page"] == m["pdf_page"]]:
            if t["reliability"] != "ok":
                reasons.append(f"table {t['table_id']}: " + "; ".join(t["warnings"][:2]))
            for w in t["warnings"]:
                if "Diagram annotation" in w and f"table {t['table_id']}" not in " ".join(reasons):
                    reasons.append(f"table {t['table_id']}: {w}")
        for f in facts:
            if f["pdf_page"] == m["pdf_page"] and any(x in f["flags"] for x in ("unit_not_printed", "unit_inconsistent_across_pages", "label_not_printed")) \
                    or (f["pdf_page"] == m["pdf_page"] and any(str(x).startswith("code_format_anomaly") for x in f["flags"])):
                reasons.append(f"{f['fact_id']} {f.get('parameter')}: " + ", ".join(f["flags"]))
        if m["flags"]:
            reasons += m["flags"]
        if reasons:
            verify.append({"pdf_page": m["pdf_page"], "printed_page": m["printed_page"], "reasons": reasons})
        per_page.append({"pdf_page": m["pdf_page"], "printed_page": m["printed_page"], "section": m["section"], "subsystem": m["subsystem"],
                         "document_version": m["document_version"], "characters": p["n_chars"], "body_lines": p["n_body_lines"],
                         "tables": tcount[m["pdf_page"]], "images": p["n_images"], "diagram_text_items": p["n_diagram_text"],
                         "chunks": ccount[m["pdf_page"]]})
    versions = collections.defaultdict(list)
    for p in pages:
        versions[p["meta"]["document_version"]].append(p["meta"]["printed_page"])
    warnings = list(knowledge["warnings"])
    if len([v for v in versions if v]) > 1:
        warnings.append("The ingested pages carry different document versions: " + "; ".join(
            f"{v}: {pp[0]}..{pp[-1]}" for v, pp in versions.items()) + ". Version/applicability must be confirmed before treating all values as one manual revision.")
    warnings.append("Every page contains at least one image/diagram. Image and diagram content was NOT PROCESSED; only extractable text and tables were used.")
    for t in tables:
        for r in t["rows"]:
            for fl in r.get("flags", []):
                if str(fl).startswith("code_format_anomaly"):
                    warnings.append(f"ROT code format anomaly on printed page {t['printed_page']}: {r['code']} ({r['label']})")
    ext = sorted({ref for r in page_results for ref in r["ext_refs"]})
    if ext:
        warnings.append(f"The text refers to {len(ext)} manual procedures that are not part of the ingested PDF (e.g. {', '.join(ext[:5])}).")
    by_tag = collections.defaultdict(list)
    for f in facts:
        for tg in f.get("tags", []):
            by_tag[tg].append(f["fact_id"])
    def ids(pred): return [f["fact_id"] for f in facts if pred(f)]
    cats = {
        "front_brake_system": ids(lambda f: f["subsystem"] == "Front Disc Brake"),
        "rear_brake_system": ids(lambda f: f["subsystem"] == "Rear Disc Brakes"),
        "handbrake": ids(lambda f: f["subsystem"] == "Hand Brake"),
        "brake_fluid": ids(lambda f: f.get("component") == "brake fluid" or "brake fluid" in (f.get("source_text") or "").lower()),
        "maintenance_schedules": ids(lambda f: f["kind"] == "maintenance_interval"),
        "component_specifications": ids(lambda f: f["kind"] == "specification"),
        "inspection_procedures": by_tag.get("inspection", []),
        "replacement_requirements": by_tag.get("replacement", []),
        "troubleshooting_information": by_tag.get("troubleshooting", []),
    }
    return {
        "generated_at": now_iso(), "source_documents": source_docs,
        "summary": {"total_pdf_pages": len(pages), "pages_successfully_processed": len(pages) - len(empty),
                    "pages_with_extractable_text": len(pages) - len(empty), "pages_with_tables": len(with_tables),
                    "tables_extracted": len(tables), "empty_or_scanned_pages": empty, "scanned_pages": [],
                    "pages_with_images_or_diagrams_not_processed": with_images,
                    "pages_requiring_manual_verification": [v["pdf_page"] for v in verify],
                    "extracted_specifications": sum(1 for f in facts if f["kind"] == "specification"),
                    "repair_operation_codes": sum(1 for f in facts if f["kind"] == "repair_operation_code"),
                    "extracted_maintenance_rules": sum(1 for r in rules if r["established"]),
                    "maintenance_rule_gaps": sum(1 for r in rules if not r["established"]),
                    "generated_chunks": len(chunks), "chunks_by_type": dict(collections.Counter(c["content_type"] for c in chunks)),
                    "facts_total": len(facts), "facts_by_kind": dict(collections.Counter(f["kind"] for f in facts)),
                    "extraction_warnings": len(warnings)},
        "applicability": {"vehicle": VEHICLE_NAME, "statement": "The model name appears only in a header graphic (image) and is not extractable text. "
                          "No model years or variants are stated in the extractable text. Applicability is therefore user-declared.",
                          "document_versions": {k or "unidentified": v for k, v in versions.items()}},
        "pages": per_page, "pages_requiring_manual_verification": verify, "categories": cats,
        "specifications": [f for f in facts if f["kind"] == "specification"],
        "repair_operation_codes": [f for f in facts if f["kind"] == "repair_operation_code"],
        "text_facts": [f for f in facts if f["kind"] not in ("specification", "repair_operation_code")],
        "maintenance_rules": rules, "knowledge_gaps": knowledge["gaps"], "interval_mentions_in_text": knowledge["interval_mentions"],
        "tables": [{k: t[k] for k in ("table_id", "table_type", "pdf_page", "printed_page", "subsystem", "reliability", "warnings")} | {"rows": len(t["rows"])} for t in tables],
        "warnings": warnings, "index": index_meta,
    }


def report_markdown(r: dict[str, Any]) -> str:
    s = r["summary"]
    L = ["# Brake manual extraction report", "", f"Generated: {r['generated_at']}", ""]
    L += ["## Source documents", *[f"- `{d['file']}` — {d['total_pages']} pages — sha256 `{d['sha256'][:16]}…`" for d in r["source_documents"]], ""]
    L += ["## Summary", "", "| Metric | Value |", "|---|---|"]
    for k, v in s.items():
        L.append(f"| {k.replace('_', ' ')} | {v if not isinstance(v, list) else (', '.join(map(str, v)) or '—')} |")
    L += ["", "## Applicability", r["applicability"]["statement"], ""]
    L += [f"- {k}: printed pages {v[0]} … {v[-1]}" for k, v in r["applicability"]["document_versions"].items()]
    L += ["", "## Knowledge gaps (facts the manual does NOT establish)", *[f"- **{g['code']}** — {g['text']}" for g in r["knowledge_gaps"]], ""]
    L += ["## Extracted specifications", "", "| Fact | Component | Parameter | Value | Unit | Printed p. | PDF p. | Flags |", "|---|---|---|---|---|---|---|---|"]
    for f in r["specifications"]:
        L.append(f"| {f['fact_id']} | {f['component']} | {f['parameter']} | {f['value_text']} | {f['unit'] or '—'} | {f['printed_page']} | {f['pdf_page']} | {', '.join(f['flags']) or ''} |")
    L += ["", "## Maintenance rules", "", "| Rule | Established | Requirement | Source |", "|---|---|---|---|"]
    for ru in r["maintenance_rules"]:
        src = f"p.{ru['source']['printed_page']} (PDF {ru['source']['pdf_page']})" if ru["source"] else "—"
        L.append(f"| {ru['rule_id']} | {'yes' if ru['established'] else '**NO**'} | {ru['requirement']} | {src} |")
    L += ["", "## Pages requiring manual verification", *[f"- PDF p.{v['pdf_page']} (printed {v['printed_page']}): " + " / ".join(v["reasons"]) for v in r["pages_requiring_manual_verification"]], ""]
    L += ["## Extraction warnings", *[f"- {w}" for w in r["warnings"]], "", "## Per-page overview", "",
          "| PDF p. | Printed | Section | Sub-system | Version | Tables | Images | Chunks |", "|---|---|---|---|---|---|---|---|"]
    for p in r["pages"]:
        L.append(f"| {p['pdf_page']} | {p['printed_page']} | {p['section']} | {p['subsystem']} | {p['document_version']} | {p['tables']} | {p['images']} | {p['chunks']} |")
    return "\n".join(L)