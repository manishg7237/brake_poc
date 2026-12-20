"""Health, ingestion, system status."""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from ...ingestion.pipeline import list_source_pdfs, needs_processing, read_state, run_ingestion, validate_pdf_file
from ...schemas.models import ApiMessage, IngestRequest
from ..dependencies import AppState, get_state

router = APIRouter()


@router.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/ingestion/process", tags=["ingestion"])
def process(req: IngestRequest, st: AppState = Depends(get_state)) -> dict[str, Any]:
    if not st.lock.acquire(blocking=False):
        raise HTTPException(409, "An ingestion run is already in progress")
    try:
        try:
            res = run_ingestion(st.settings, st.db, force=req.force)
        except FileNotFoundError as e:
            raise HTTPException(404, str(e))
        except ValueError as e:
            raise HTTPException(422, str(e))
        st.load()
        return res
    finally:
        st.lock.release()


@router.post("/ingestion/upload", tags=["ingestion"], response_model=ApiMessage)
async def upload(file: UploadFile = File(...), st: AppState = Depends(get_state)) -> ApiMessage:
    name = Path(file.filename or "").name
    if not name.lower().endswith(".pdf") or any(c in name for c in '\\/:*?"<>|'):
        raise HTTPException(422, "Upload a .pdf file with a simple file name")
    dest = st.settings.source_dir / name
    tmp = dest.with_suffix(".tmp")
    size = 0
    with open(tmp, "wb") as f:
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > st.settings.max_upload_mb * 1024 * 1024:
                f.close(); tmp.unlink(missing_ok=True)
                raise HTTPException(413, f"PDF larger than {st.settings.max_upload_mb} MB")
            f.write(chunk)
    try:
        validate_pdf_file(tmp, st.settings.max_upload_mb)
    except ValueError as e:
        tmp.unlink(missing_ok=True)
        raise HTTPException(422, str(e))
    shutil.move(tmp, dest)
    return ApiMessage(message=f"Saved {name}. Now run ingestion.")


@router.get("/ingestion/status", tags=["ingestion"])
def ingestion_status(st: AppState = Depends(get_state)) -> dict[str, Any]:
    s = st.settings
    state = read_state(s)
    return {"source_pdfs": [p.name for p in list_source_pdfs(s)], "processed": bool(state), "needs_processing": needs_processing(s) if list_source_pdfs(s) else False,
            "state": state}


@router.get("/ingestion/report", tags=["ingestion"])
def report(st: AppState = Depends(get_state)) -> dict[str, Any]:
    p = st.settings.extracted_dir / "extraction_report.json"
    if not p.exists():
        raise HTTPException(404, "No extraction report yet; run ingestion")
    return json.loads(p.read_text(encoding="utf-8"))


@router.get("/system/status", tags=["system"])
def system_status(st: AppState = Depends(get_state)) -> dict[str, Any]:
    s = st.settings
    state = read_state(s) or {}
    rep_p = s.extracted_dir / "extraction_report.json"
    summary = json.loads(rep_p.read_text(encoding="utf-8"))["summary"] if rep_p.exists() else {}
    idx = st.index_meta
    return {
        "pdf": {"files": [p.name for p in list_source_pdfs(s)], "processed": bool(state), "processed_at": state.get("processed_at"),
                "needs_processing": needs_processing(s) if list_source_pdfs(s) else False,
                "total_pages": summary.get("total_pdf_pages"), "indexed_pages": summary.get("pages_with_extractable_text"),
                "empty_pages": summary.get("empty_or_scanned_pages"), "pages_requiring_verification": summary.get("pages_requiring_manual_verification")},
        "counts": {"chunks": state.get("chunks"), "tables": state.get("tables"), "specifications": summary.get("extracted_specifications"),
                   "facts": state.get("facts"), "maintenance_rules_established": summary.get("extracted_maintenance_rules"),
                   "maintenance_rule_gaps": summary.get("maintenance_rule_gaps")},
        "faiss_index": {"exists": (s.indexes_dir / "embeddings.npy").exists(), "engine": idx.get("vector_engine"), "vectors": idx.get("vectors"),
                        "dimension": idx.get("dimension")},
        "sqlite_index": {"path": str(s.db_path), "chunks_indexed": st.db.count_chunks(), "fts5": True},
        "embeddings": {"requested_provider": s.embedding_provider, "requested_model": s.embedding_model, "effective_backend": idx.get("embedding_backend"),
                       "effective_model": idx.get("embedding_model"), "fallback_reason": idx.get("fallback_reason")},
        "reranker": {"enabled": s.reranker_enabled, "active": st.reranker.active, "model": s.reranker_model, "error": st.reranker.error},
        "llm": st.llm.health(), "ready": st.ready,
        "knowledge_gaps": (st.knowledge or {}).get("gaps", []),
    }
