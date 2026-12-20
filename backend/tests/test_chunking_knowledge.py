import json

from backend.engine.maintenance_rules import build_rules


def load(ing, name):
    return json.loads((ing["settings"].processed_dir / name).read_text(encoding="utf-8"))


def test_chunk_metadata_complete(ingested):
    for c in load(ingested, "chunks.json"):
        for k in ("vehicle", "system", "subsystem", "pdf_page", "printed_page", "content_type", "source_document", "text", "chunk_id"):
            assert k in c
        assert c["pdf_page"] >= 1 and c["printed_page"]


def test_spec_values_never_separated_from_units(ingested):
    specs = [c for c in load(ingested, "chunks.json") if c["content_type"] == "specification"]
    assert specs
    for c in specs:
        assert " mm" in c["text"] or " Î¼m" in c["text"] or "Nm" in c["text"] or "lb" in c["text"] or "unit" in c["text"] or "DOT" in c["text"].upper() or "unit: " in c["text"]
    thick = next(c for c in specs if "Brake disc Min. thickness = 30" in c["text"])
    assert "30 mm" in thick["text"] and thick["printed_page"] == "6-3-2"


def test_condition_kept_with_action(ingested):
    chunks = load(ingested, "chunks.json")
    proc = [c for c in chunks if c["content_type"] == "procedure" and c["printed_page"] == "6-5-3" and "Adjust cable equally" in c["text"]]
    assert proc and "not binding" in proc[0]["text"] and "warning light is off" in proc[0]["text"]


def test_warning_boxes_kept_whole(ingested):
    w = [c for c in load(ingested, "chunks.json") if c["content_type"] == "warning" and "NEW BOLTS" in c["text"].upper()]
    assert w and all("BREAK" in c["text"].upper() for c in w)


def test_heading_context_carried_across_pages(ingested):
    c = [c for c in load(ingested, "chunks.json") if c["content_type"] == "procedure" and c["pdf_page"] == 13]
    assert any("Handbrake Pad Set-Renew" in x["heading"] for x in c)


def test_diagram_labels_not_in_chunks(ingested):
    assert not any("Brake Hose Assy" in c["text"] for c in load(ingested, "chunks.json") if c["content_type"] == "description")


def test_knowledge_facts_and_rules(ingested):
    k = load(ingested, "knowledge.json")
    facts = {f["parameter_key"]: f for f in k["facts"] if f["kind"] == "specification"}
    assert facts["front.disc_min_thickness"]["value"] == 30 and facts["front.disc_min_thickness"]["printed_page"] == "6-3-2"
    assert facts["rear.disc_min_thickness"]["value"] == 26 and facts["handbrake.pad_min_lining_thickness"]["value"] == 2
    assert "unit_not_printed" in facts["rear.pad_min_lining_thickness"]["flags"]
    assert "unit_inconsistent_across_pages" in facts["rear.disc_runout_max"]["flags"]
    assert not k["schedule_found"]
    rules = {r.rule_id: r for r in build_rules(k)}
    assert rules["front_disc_min_thickness"].threshold == 30 and rules["front_disc_min_thickness"].established
    assert rules["rear_pad_min_lining"].assumptions            # unit assumption is declared, not hidden
    for gap in ("brake_fluid_renewal_interval", "service_pad_inspection_interval", "brake_hose_inspection_interval"):
        assert not rules[gap].established


def test_troubleshooting_statement_extracted_with_cause_effect(ingested):
    k = load(ingested, "knowledge.json")
    f = next(f for f in k["facts"] if "squeal" in f["source_text"].lower())
    assert f["cause"] == "the handbrake pads are binding" and f["printed_page"] == "6-5-4"
