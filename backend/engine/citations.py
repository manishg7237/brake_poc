"""Citations are always built from real chunk / fact records - never typed in by hand or by an LLM."""
from __future__ import annotations

from typing import Any


def make_citation(rec: dict[str, Any], cid: str | None = None, quote: str | None = None) -> dict[str, Any]:
    text = quote or rec.get("source_text") or rec.get("text") or ""
    return {"citation_id": cid or rec.get("chunk_id") or rec.get("fact_id"),
            "chunk_id": rec.get("chunk_id"), "fact_id": rec.get("fact_id"), "table_id": rec.get("table_id"),
            "subsystem": rec.get("subsystem"), "section": rec.get("section"),
            "printed_page": rec.get("printed_page"), "pdf_page": rec.get("pdf_page"),
            "original_pdf_page": rec.get("original_pdf_page"), "document_version": rec.get("document_version"),
            "content_type": rec.get("content_type"), "source_document": rec.get("source_document"),
            "text": text, "flags": rec.get("flags", [])}
