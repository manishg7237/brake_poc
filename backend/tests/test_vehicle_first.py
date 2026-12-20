"""Vehicle-first workflow: registration -> context initialisation -> gated dashboard -> context-aware interaction."""
from fastapi.testclient import TestClient

from backend.main import create_app

V = {"manufacturer": "Aston Martin", "model": "V8 Vantage", "variant": "Coupe", "manufacturing_year": 2012, "mileage_km": 45000}


def fresh(ingested):
    c = ingested["client"]
    c.delete("/api/vehicle")
    return c


def test_dashboard_endpoints_blocked_until_vehicle_registered(ingested):
    c = fresh(ingested)
    assert c.get("/api/vehicle/context").json()["registered"] is False
    assert c.post("/api/manual/ask", json={"question": "What is the minimum front disc thickness?"}).status_code == 428
    assert c.post("/api/maintenance/evaluate", json={}).status_code == 428
    assert c.post("/api/troubleshooting/ask", json={"symptoms": "grinding noise"}).status_code == 428
    assert c.patch("/api/vehicle/profile", json={"mileage_km": 5}).status_code == 428


def test_registration_requires_year_and_mileage(ingested):
    c = fresh(ingested)
    assert c.post("/api/vehicle/register", json={"model": "V8 Vantage"}).status_code == 422
    assert c.post("/api/vehicle/register", json={"model": "V8 Vantage", "manufacturing_year": 2012}).status_code == 422
    assert c.post("/api/vehicle/register", json={**V, "mileage_km": -3}).status_code == 422


def test_uncovered_vehicle_is_rejected_and_dashboard_stays_blocked(ingested):
    c = fresh(ingested)
    for body in ({"manufacturer": "Ford", "model": "Focus"}, {"manufacturer": "Aston Martin", "model": "V12 Vantage"}):
        ctx = c.post("/api/vehicle/register", json={**body, "manufacturing_year": 2014, "mileage_km": 1000}).json()["context"]
        assert ctx["dashboard_enabled"] is False and ctx["applicability"]["supported"] is False and ctx["applicable_specifications"] == []
        r = c.post("/api/manual/ask", json={"question": "What is the minimum front disc thickness?"})
        assert r.status_code == 428 and "not covered" in r.json()["detail"]


def test_context_initialisation_contents(ingested):
    c = fresh(ingested)
    ctx = c.post("/api/vehicle/register", json=V).json()["context"]
    assert ctx["dashboard_enabled"] and ctx["vehicle_label"] == "2012 Aston Martin V8 Vantage Coupe Â· 45,000 km"
    a = ctx["applicability"]
    assert a["supported"] and a["variant_verified"] is False and a["model_year_verified"] is False       # never claims verification
    spec = next(s for s in ctx["applicable_specifications"] if s["parameter_key"] == "front.disc_min_thickness")
    assert spec["value_text"] == "30 mm" and spec["printed_page"] == "6-3-2" and spec["pdf_page"] == 2 and spec["used_by_rules"]
    assert ctx["rules"]["established"] == 8 and ctx["rules"]["not_established"] == 4
    assert any("no maintenance schedule" in w for w in ctx["warnings"])
    assert ctx["manual"]["document_versions"]


def test_vehicle_and_context_persist_across_restart(ingested):
    c = fresh(ingested)
    c.post("/api/vehicle/register", json=V)
    again = TestClient(create_app(ingested["settings"]))
    got = again.get("/api/vehicle/context").json()
    assert got["registered"] and got["profile"]["mileage_km"] == 45000 and got["dashboard_enabled"]


def test_questions_use_registered_vehicle_without_reentry(ingested):
    c = fresh(ingested)
    c.post("/api/vehicle/register", json={**V, "measurements": {"front_disc_thickness_mm": 29.5}})
    d = c.post("/api/manual/ask", json={"question": "What is the minimum front brake disc thickness?"}).json()   # payload carries ONLY the question
    assert "30 mm" in d["answer"] and d["vehicle_summary"].startswith("2012 Aston Martin")
    assert "below the manufacturer minimum" in d["vehicle_answer"] and "29.5" in d["vehicle_answer"] and d["vehicle_assessment"][0]["status"] == "URGENT_PROFESSIONAL_INSPECTION"


def test_missing_information_is_requested_then_used(ingested):
    c = fresh(ingested)
    c.post("/api/vehicle/register", json=V)
    q = {"question": "When should my brake fluid be replaced?"}
    d = c.post("/api/manual/ask", json=q).json()
    assert "does not establish" in d["answer"] and not d["sufficient_evidence"]
    assert [n["field"] for n in d["needs_information"]] == ["last_brake_fluid_date"]
    assert c.patch("/api/vehicle/profile", json={"last_brake_fluid_date": "2023-12-03"}).status_code == 200      # answer the follow-up only
    d = c.post("/api/manual/ask", json=q).json()
    assert d["needs_information"] == [] and "2023-12-03" in d["vehicle_answer"] and "cannot be classed as due" in d["vehicle_answer"]


def test_what_is_due_asks_first_then_answers_from_vehicle_data(ingested):
    c = fresh(ingested)
    c.post("/api/vehicle/register", json=V)
    q = {"question": "What brake maintenance is due for my vehicle?"}
    d = c.post("/api/manual/ask", json=q).json()
    assert d["intent"] == "maintenance_due" and d["answer_mode"] == "rule_engine" and "can't give a personalised recommendation" in d["answer"]
    assert d["needs_information"] and all(n["blocking"] for n in d["needs_information"]) and d["citations"] == []
    c.patch("/api/vehicle/profile", json={"measurements.front_disc_thickness_mm": 29.5, "last_service_date": "2025-06-01"})
    d = c.post("/api/manual/ask", json=q).json()
    assert d["needs_information"] == [] and "URGENT" in d["answer"] and "2012 Aston Martin V8 Vantage" in d["answer"]
    assert d["citations"] and d["citations"][0]["printed_page"] == "6-3-2" and "[E1]" in d["answer"]


def test_maintenance_tab_blocks_until_information_exists(ingested):
    c = fresh(ingested)
    c.post("/api/vehicle/register", json=V)
    m = c.post("/api/maintenance/evaluate", json={}).json()
    assert m["personalised"] is False and m["recommendations"] == [] and m["needs_information"]
    c.patch("/api/vehicle/profile", json={"last_brake_fluid_date": "2023-12-03"})
    m = c.post("/api/maintenance/evaluate", json={"as_of": "2026-12-03"}).json()
    assert m["personalised"] is True and m["recommendations"] and m["follow_up_questions"]


def test_troubleshooting_uses_vehicle(ingested):
    c = fresh(ingested)
    c.post("/api/vehicle/register", json={**V, "measurements": {"front_pad_lining_mm": 2.0}})
    d = c.post("/api/troubleshooting/ask", json={"symptoms": "grinding noise when braking"}).json()
    assert d["vehicle_summary"].startswith("2012") and d["possible_causes"] == []
    assert any(x["rule_id"] == "front_pad_min_lining" and x["status"] == "URGENT_PROFESSIONAL_INSPECTION" for x in d["vehicle_checks"])
    assert d["needs_information"]


def test_patch_validation(ingested):
    c = fresh(ingested)
    c.post("/api/vehicle/register", json=V)
    assert c.patch("/api/vehicle/profile", json={"mileage_km": -1}).status_code == 422
    assert c.patch("/api/vehicle/profile", json={"measurements.front_disc_thickness_mm": -5}).status_code == 422


def test_loosely_related_statements_are_not_presented_as_causes(ingested):
    c = fresh(ingested)
    c.post("/api/vehicle/register", json=V)
    for symptom in ("vehicle pulling to one side when braking", "unusual brake pedal feel"):
        d = c.post("/api/troubleshooting/ask", json={"symptoms": symptom}).json()
        assert d["possible_causes"] == [], symptom                      # the manual states no cause for these
        assert d["not_established_by_manual"] and d["safety_warnings"]
    d = c.post("/api/troubleshooting/ask", json={"symptoms": "vehicle pulling to one side when braking"}).json()
    assert any(r["kind"] == "related_statement_not_a_stated_cause" and "TWISTED" in r["text"].upper() for r in d["related_references"])


def test_rear_disc_specification_lists_disc_values_before_other_components(ingested):
    res = ingested["state"].qa.ask("What is the rear brake disc specification?")
    first = res["answer"].split("\n")[0]
    assert not first.startswith("â€¢ Rear Disc Brakes - Oils/Greases")        # the standalone brake-fluid fact must not lead
    assert "28.0" in res["answer"] and "26.0" in res["answer"]               # initial and minimum rear disc thickness are present


def test_symptom_questions_in_ask_tab_use_evidence_based_path(ingested):
    c = fresh(ingested)
    c.post("/api/vehicle/register", json=V)
    d = c.post("/api/manual/ask", json={"question": "What could cause rear brake squealing?"}).json()
    assert d["answer_mode"] == "troubleshooting" and "handbrake pads are binding" in d["answer"]
    assert any(x["printed_page"] == "6-5-4" for x in d["citations"]) and "[E1]" in d["answer"]
    d = c.post("/api/manual/ask", json={"question": "Why is there a grinding noise when I brake?"}).json()
    assert not d["sufficient_evidence"] and "does not state a cause" in d["answer"] and d["safety_note"]


def test_warning_light_statements_are_clean(ingested):
    c = fresh(ingested)
    c.post("/api/vehicle/register", json=V)
    t = c.post("/api/troubleshooting/ask", json={"symptoms": "brake warning light is on"}).json()
    stm = [x["statement"] for x in t["possible_causes"]]
    assert any("brake fluid level is low" in x for x in stm) and any("handbrake warning lamp" in x for x in stm)
    assert not any(x.startswith("Ensure") for x in stm) and not any("â€¢" in x for x in stm)
