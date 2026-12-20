"""Deterministic rule engine tests: no LLM, no retrieval (searcher=None) - pure rules."""
import json
from datetime import date

import pytest

from backend.engine.maintenance_rules import build_rules
from backend.engine.recommendation_engine import RecommendationEngine
from backend.engine.vehicle_profile import VehicleProfile

TODAY = date(2026, 12, 3)


@pytest.fixture(scope="module")
def engine(ingested):
    k = json.loads((ingested["settings"].processed_dir / "knowledge.json").read_text(encoding="utf-8"))
    return RecommendationEngine([r.to_dict() for r in build_rules(k)], None)


def ev(engine, **kw):
    p = VehicleProfile(**{"model": "V8 Vantage", "manufacturing_year": 2012, "mileage_km": 50000, **kw})
    res = engine.evaluate(p, TODAY)
    return {r["rule_id"]: r for r in res["recommendations"]}, res


@pytest.mark.parametrize("field,val,rule,status", [
    ("front_disc_thickness_mm", 29.5, "front_disc_min_thickness", "URGENT_PROFESSIONAL_INSPECTION"),
    ("front_disc_thickness_mm", 30.0, "front_disc_min_thickness", "DUE"),
    ("front_disc_thickness_mm", 31.0, "front_disc_min_thickness", "NOT_DUE"),
    ("rear_disc_thickness_mm", 25.9, "rear_disc_min_thickness", "URGENT_PROFESSIONAL_INSPECTION"),
    ("rear_pad_lining_mm", 2.0, "rear_pad_min_lining", "URGENT_PROFESSIONAL_INSPECTION"),
    ("front_pad_lining_mm", 3.0, "front_pad_min_lining", "NOT_DUE"),
    ("handbrake_pad_lining_mm", 1.9, "handbrake_pad_min_lining", "URGENT_PROFESSIONAL_INSPECTION"),
    ("handbrake_pad_lining_mm", 2.0, "handbrake_pad_min_lining", "DUE"),
    ("front_disc_runout_um", 80, "front_disc_runout", "INSPECTION_REQUIRED"),
    ("front_disc_runout_um", 40, "front_disc_runout", "NOT_DUE"),
    ("handbrake_lever_clicks", 7, "handbrake_cable_adjustment", "INSPECTION_REQUIRED"),
    ("handbrake_lever_clicks", 4, "handbrake_cable_adjustment", "NOT_DUE"),
])
def test_limit_rules(engine, field, val, rule, status):
    items, _ = ev(engine, measurements={field: val})
    assert items[rule]["status"] == status


def test_limits_are_read_from_the_manual_not_hardcoded(engine):
    items, _ = ev(engine, measurements={"front_disc_thickness_mm": 29.5})
    it = items["front_disc_min_thickness"]
    assert "30" in it["manufacturer_requirement"] and it["citations"][0]["printed_page"] == "6-3-2" and it["citations"][0]["pdf_page"] == 2


def test_handbrake_and_service_pad_limits_differ(engine):
    items, _ = ev(engine, measurements={"rear_pad_lining_mm": 2.2, "handbrake_pad_lining_mm": 2.2})
    assert items["rear_pad_min_lining"]["status"] == "URGENT_PROFESSIONAL_INSPECTION"     # 2.2 < 2.5
    assert items["handbrake_pad_min_lining"]["status"] == "NOT_DUE"                         # 2.2 > 2.0


def test_missing_measurement_is_insufficient_information(engine):
    items, res = ev(engine)
    assert items["front_disc_min_thickness"]["status"] == "INSUFFICIENT_INFORMATION"
    assert "front disc thickness measurement (mm)" in res["missing_information"]


def test_assumptions_declared_for_ambiguous_units(engine):
    items, _ = ev(engine, measurements={"rear_pad_lining_mm": 3.0})
    assert any("no unit" in a for a in items["rear_pad_min_lining"]["assumptions"])


def test_brake_fluid_three_years_is_not_called_due_without_manual_interval(engine):
    items, _ = ev(engine, last_brake_fluid_date="2023-12-03")
    it = items["brake_fluid_renewal_interval"]
    assert it["status"] == "INSUFFICIENT_INFORMATION" and not it["requirement_established"] and "does not establish" in it["reason"]
    assert it["history"] and "2023-12-03" in it["history"]


@pytest.mark.parametrize("year,km", [(2008, 9000), (2010, 95000)])
def test_old_or_high_mileage_never_invents_due(engine, year, km):
    _, res = ev(engine, manufacturing_year=year, mileage_km=km)
    assert not any(r["status"] in ("DUE", "UPCOMING") for r in res["recommendations"])


def test_unknown_service_history_is_not_assumed_missed(engine):
    _, res = ev(engine, previous_owners=3)
    assert not any(r["status"] in ("DUE", "URGENT_PROFESSIONAL_INSPECTION") for r in res["recommendations"])


def test_usage_and_owners_do_not_change_statuses(engine):
    base, _ = ev(engine, measurements={"front_pad_lining_mm": 3.0})
    ctx, res = ev(engine, measurements={"front_pad_lining_mm": 3.0}, usage_type="commercial", driver_usage="multiple", previous_owners=5)
    assert {k: v["status"] for k, v in base.items()} == {k: v["status"] for k, v in ctx.items()}
    assert res["context_notes"] and "did not change" in res["context_notes"][0]


def test_symptom_with_safety_keyword_is_urgent(engine):
    items, _ = ev(engine, symptoms="brake pedal feels spongy")
    assert items["reported_symptoms"]["status"] == "URGENT_PROFESSIONAL_INSPECTION" and items["reported_symptoms"]["safety_note"]
    items, _ = ev(engine, symptoms="faint noise")
    assert items["reported_symptoms"]["status"] == "INSPECTION_REQUIRED"


def test_unsupported_model_rejected(engine):
    res = engine.evaluate(VehicleProfile(manufacturer="Ford", model="Focus"), TODAY)
    assert not res["applicability"]["supported"] and res["recommendations"] == []


def test_applicability_year_never_claimed_verified(engine):
    _, res = ev(engine)
    assert res["applicability"]["model_year_verified"] is False


def test_sorted_by_priority(engine):
    _, res = ev(engine, measurements={"front_disc_thickness_mm": 29.0, "front_pad_lining_mm": 5})
    pr = [r["priority"] for r in res["recommendations"]]
    assert pr == sorted(pr) and res["summary"]["overall_status"] == "URGENT_PROFESSIONAL_INSPECTION"


def test_invalid_input_rejected():
    with pytest.raises(Exception):
        VehicleProfile(mileage_km=-5)
    with pytest.raises(Exception):
        VehicleProfile(measurements={"front_disc_thickness_mm": -1})


def test_interval_rules_when_schedule_is_present(with_schedule):
    """Integration: ingest brake PDF + optional schedule supplement -> interval rules become established."""
    st = with_schedule["state"]
    rules = {r["rule_id"]: r for r in st.rules}
    assert rules["brake_fluid_renewal_interval"]["established"] and rules["brake_fluid_renewal_interval"]["time_trigger_months"] == 24
    assert rules["brake_fluid_renewal_interval"]["source"]["printed_page"] == "20-1-12"
    eng = RecommendationEngine(st.rules, None, 60, 1000)
    mk = lambda **kw: eng.evaluate(VehicleProfile(model="V8 Vantage", manufacturing_year=2012, mileage_km=60000, **kw), TODAY)["recommendations"]
    fluid = lambda recs: next(r for r in recs if r["rule_id"] == "brake_fluid_renewal_interval")
    assert fluid(mk(last_brake_fluid_date="2023-12-03"))["status"] == "DUE"
    assert fluid(mk(last_brake_fluid_date="2024-12-20"))["status"] == "UPCOMING"
    assert fluid(mk(last_brake_fluid_date="2026-06-01"))["status"] == "NOT_DUE"
    assert fluid(mk())["status"] == "INSUFFICIENT_INFORMATION"
    pad = next(r for r in mk(last_service_date="2025-01-10", last_service_mileage_km=40000) if "inspect_service_brake_pads" in r["rule_id"])
    assert pad["status"] == "DUE" and pad["manufacturer_requirement"].startswith("Inspect service brake pads")
    assert "60%" in (next(r for r in st.rules if "inspect_service_brake_pads" in r["rule_id"])["replacement_condition"])
