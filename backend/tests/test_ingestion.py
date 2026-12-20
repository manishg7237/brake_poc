import json
from pathlib import Path

from backend.ingestion.metadata_extractor import extract_page_metadata
from backend.ingestion.pdf_extractor import extract_pages
from backend.ingestion.pipeline import validate_pdf_file
from backend.ingestion.table_extractor import extract_tables, parse_value
from backend.tests.conftest import PDF

import pytest


@pytest.fixture(scope="module")
def pages():
    return extract_pages(PDF)


def meta(pages, n):
    return extract_page_metadata(pages[n - 1])


def test_page_count_and_text(pages):
    assert len(pages) == 39
    empty = [p.pdf_page for p in pages if not p.lines]
    assert empty == [27, 28, 34]


def test_printed_vs_pdf_page_are_separate(pages):
    assert meta(pages, 2)["printed_page"] == "6-3-2"
    assert meta(pages, 7)["printed_page"] == "6-4-1"
    assert meta(pages, 11)["printed_page"] == "6-5-1"
    assert meta(pages, 38)["printed_page"] == "6-9-4"      # not fooled by the in-text reference to page 6-7-3
    assert meta(pages, 2)["pdf_page"] == 2


def test_section_subsystem_version(pages):
    m = meta(pages, 2)
    assert (m["section"], m["subsystem"], m["document_version"]) == ("06.03", "Front Disc Brake", "Version 6, March 2010")
    assert meta(pages, 7)["document_version"] == "May 2007"
    assert meta(pages, 35)["document_version"] == "Issue 4, November 2008"
    assert meta(pages, 1)["section"] == "06.00"


def test_original_pdf_page_never_invented(ingested):
    chunks = json.loads((ingested["settings"].processed_dir / "chunks.json").read_text(encoding="utf-8"))
    assert all(c["original_pdf_page"] is None for c in chunks)


def test_table_front_specification(pages):
    t = [t for t in extract_tables(pages[1], meta(pages, 2)) if t["table_type"] == "specification"]
    rows = {(r["group"], r["label"]): r for tb in t for r in tb["rows"]}
    assert rows[("Brake discs", "Brake disc Min. thickness")]["values"][0]["number"] == 30.0
    assert rows[("Brake discs", "Brake disc initial thickness")]["values"][0]["unit"] == "mm"
    runout = rows[("Brake discs", "Brake Disc â€˜Runoutâ€™")]["values"][0]
    assert (runout["comparator"], runout["number"], runout["unit"]) == ("<", 70.0, "Î¼m")
    assert rows[("Brake pads", "Minimum lining thickness")]["values"][0]["number"] == 2.5


def test_torque_table_keeps_two_unit_columns(pages):
    t = [t for t in extract_tables(pages[1], meta(pages, 2)) if t["table_type"] == "specification"]
    row = next(r for tb in t for r in tb["rows"] if r["label"] == "Brake Hose Unions")
    assert [v["text"] for v in row["values"]] == ["22", "16.5"] and row["units"] == ["Nm", "lb ft"]
    row = next(r for tb in t for r in tb["rows"] if r["label"].startswith("Handbrake Caliper"))
    assert len(row["values"]) == 2


def test_rear_table_unit_anomalies_visible(pages):
    t = [t for t in extract_tables(pages[6], meta(pages, 7)) if t["table_type"] == "specification"][0]
    rows = {r["label"]: r for r in t["rows"]}
    assert rows["Brake Disc â€˜Runoutâ€™"]["values"][0]["unit"] == "mm"          # as printed (differs from front page)
    assert rows["Minimum lining thickness"]["values"][0]["unit"] is None     # no unit printed


def test_rot_table_codes_and_context(pages):
    t = [t for t in extract_tables(pages[29], meta(pages, 30)) if t["table_type"] == "repair_operation_time"]
    codes = {(x["context_heading"], r["code"]) for x in t for r in x["rows"]}
    assert ("Brake Booster-LHD-Renew", "06.07.AC") in codes and ("Brake Booster-RHD-Renew", "06.07.AB") in codes


def test_diagram_annotations_not_treated_as_table_rows(pages):
    t = extract_tables(pages[36], meta(pages, 37))
    assert any("Diagram annotation" in w for tb in t for w in tb["warnings"])
    assert not any(r["label"] == "" and r["cells"] and "17 Nm" in r["cells"][0] for tb in t for r in tb["rows"])


def test_parse_value_variants():
    assert parse_value("21-24")["number_max"] == 24
    assert parse_value("25 (+/- 4)")["tolerance"] == 4
    assert parse_value("2mm")["unit"] == "mm"
    assert parse_value("Castrol Response Super DOT 4")["number"] is None


def test_pdf_validation(tmp_path):
    bad = tmp_path / "x.pdf"; bad.write_bytes(b"not a pdf")
    with pytest.raises(ValueError):
        validate_pdf_file(bad, 10)
    txt = tmp_path / "x.txt"; txt.write_text("hi")
    with pytest.raises(ValueError):
        validate_pdf_file(txt, 10)


def test_second_run_is_skipped_when_hash_unchanged(ingested):
    r = ingested["client"].post("/api/ingestion/process", json={"force": False})
    assert r.json()["status"] == "unchanged"


def test_extraction_report_contents(ingested):
    rep = json.loads((ingested["settings"].extracted_dir / "extraction_report.json").read_text(encoding="utf-8"))
    s = rep["summary"]
    assert s["total_pdf_pages"] == 39 and s["empty_or_scanned_pages"] == [27, 28, 34]
    assert s["extracted_specifications"] >= 30
    assert any(g["code"] == "NO_MAINTENANCE_SCHEDULE" for g in rep["knowledge_gaps"])
    assert any("different units" in w for w in rep["warnings"])
