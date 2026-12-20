"""Page-by-page text extraction with layout information (PyMuPDF).

Produces *visual lines* (column-aware) rather than raw text so that headings, tables, boxed warnings
and numbered steps can be recognised from geometry, font size, weight and colour.
Images/diagrams are never interpreted: pages containing them are only flagged.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pymupdf

COL_SPLIT_RATIO = 0.465   # x0 < ratio*width -> left column. Matches the manual's two-column layout.
LINE_TOL = 3.0            # y tolerance (pt) for putting spans on one visual line
CELL_GAP = 7.0            # horizontal gap (pt) that separates two table cells
RED = 16711680            # colour used by the manual for WARNING boxes
DIAGRAM_TEXT_SIZE = 6.5   # text smaller than this is diagram annotation (wiring labels, callouts)


@dataclass
class Cell:
    x0: float
    x1: float
    text: str
    block: int = -1


@dataclass
class VLine:
    col: int
    y0: float
    y1: float
    x0: float
    x1: float
    cells: list[Cell]
    size: float
    bold: bool
    italic: bool
    red: bool
    text: str

    def to_dict(self) -> dict[str, Any]:
        return {"col": self.col, "y": round(self.y0, 1), "x": round(self.x0, 1), "size": round(self.size, 1),
                "bold": self.bold, "italic": self.italic, "red": self.red, "text": self.text}


@dataclass
class PageData:
    pdf_page: int
    width: float
    height: float
    text: str                       # plain text in content-stream order (for verification / display)
    lines: list[VLine]              # body lines in reading order (header/footer/diagram text removed)
    header_lines: list[str]
    footer_text: str
    diagram_text: list[str]         # tiny annotation text, NOT processed as knowledge
    n_chars: int
    n_images: int
    n_raw_tables: int
    raw_tables: list[list[list[str | None]]] = field(default_factory=list)


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _spans(page: pymupdf.Page) -> list[dict[str, Any]]:
    out = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            pending_sep = False
            for s in ln["spans"]:
                if not s["text"].strip():
                    pending_sep = pending_sep or len(s["text"]) > 0   # whitespace-only run == tab/cell gap
                    continue
                x0, y0, x1, y1 = s["bbox"]
                out.append({"block": b["number"], "after_sep": pending_sep, "x0": x0, "y0": y0, "x1": x1, "y1": y1,
                            "text": s["text"].strip(), "size": s["size"], "bold": bool(s["flags"] & 16),
                            "italic": bool(s["flags"] & 2), "color": s["color"]})
                pending_sep = False
    return out


def _build_lines(spans: list[dict[str, Any]], mid_x: float) -> list[VLine]:
    cols: dict[int, list[dict[str, Any]]] = {0: [], 1: []}
    for s in spans:
        cols[0 if s["x0"] < mid_x else 1].append(s)
    lines: list[VLine] = []
    for col in (0, 1):
        ss = sorted(cols[col], key=lambda s: (s["y0"], s["x0"]))
        groups: list[list[dict[str, Any]]] = []
        for s in ss:
            if groups and abs(s["y0"] - groups[-1][0]["y0"]) <= LINE_TOL:
                groups[-1].append(s)
            else:
                groups.append([s])
        for g in groups:
            g.sort(key=lambda s: s["x0"])
            cells: list[Cell] = []
            for s in g:
                if cells and s["x0"] - cells[-1].x1 < CELL_GAP and s["block"] == cells[-1].block and not s["after_sep"]:
                    cells[-1].text += " " + s["text"]; cells[-1].x1 = s["x1"]
                else:
                    cells.append(Cell(s["x0"], s["x1"], s["text"], s["block"]))
            lines.append(VLine(col=col, y0=min(s["y0"] for s in g), y1=max(s["y1"] for s in g), x0=g[0]["x0"], x1=g[-1]["x1"],
                               cells=cells, size=max(s["size"] for s in g), bold=all(s["bold"] for s in g),
                               italic=all(s["italic"] for s in g), red=any(s["color"] == RED for s in g),
                               text=" ".join(c.text for c in cells)))
    return lines


def extract_pages(pdf_path: Path, page_numbers: list[int] | None = None) -> list[PageData]:
    doc = pymupdf.open(pdf_path)
    pages: list[PageData] = []
    for i, page in enumerate(doc, start=1):
        if page_numbers and i not in page_numbers:
            continue
        w, h = page.rect.width, page.rect.height
        spans = _spans(page)
        header = [s for s in spans if s["y0"] < 62 and s["size"] < 13.5]
        footer = [s for s in spans if s["y0"] > h - 55]
        diagram = [s for s in spans if s["size"] < DIAGRAM_TEXT_SIZE and 62 <= s["y0"] <= h - 55]
        body = [s for s in spans if 62 <= s["y0"] <= h - 55 and s["size"] >= DIAGRAM_TEXT_SIZE]
        # page 1 has a big title above y=62; keep anything >=13.5pt as body
        body += [s for s in spans if s["y0"] < 62 and s["size"] >= 13.5]
        lines = _build_lines(body, w * COL_SPLIT_RATIO)
        try:
            tabs = page.find_tables()
            raw_tables = [t.extract() for t in tabs.tables]
        except Exception:  # pragma: no cover - PyMuPDF table finder is best-effort
            raw_tables = []
        text = page.get_text("text")
        pages.append(PageData(
            pdf_page=i, width=w, height=h, text=text,
            lines=lines,
            header_lines=[s["text"] for s in sorted(header, key=lambda s: (s["y0"], s["x0"]))],
            footer_text=" ".join(s["text"] for s in sorted(footer, key=lambda s: (s["y0"], s["x0"]))),
            diagram_text=[s["text"] for s in diagram],
            n_chars=len(text.strip()), n_images=len(page.get_images()), n_raw_tables=len(raw_tables), raw_tables=raw_tables))
    doc.close()
    return pages
