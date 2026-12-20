import io

from fastapi.testclient import TestClient

from backend.main import create_app
from backend.tests.conftest import make_settings


def test_health_and_docs(ingested):
    c = ingested["client"]
    assert c.get("/api/health").json() == {"status": "ok"}
    assert c.get("/openapi.json").status_code == 200 and c.get("/docs").status_code == 200


def test_endpoints_blocked_before_registration_and_ingestion(tmp_path):
    c = TestClient(create_app(make_settings(tmp_path, [])))
    assert c.post("/api/manual/ask", json={"question": "min disc thickness?"}).status_code == 428
    assert c.post("/api/ingestion/process", json={}).status_code == 404            # no PDF present
    assert c.post("/api/vehicle/register", json=BASE_VEHICLE).status_code == 404   # registration needs a manual to validate against
    s = c.get("/api/system/status").json()
    assert s["ready"] is False and s["pdf"]["files"] == []


BASE_VEHICLE = {"manufacturer": "Aston Martin", "model": "V8 Vantage", "manufacturing_year": 2012, "mileage_km": 45000}


def register(c):
    r = c.post("/api/vehicle/register", json=BASE_VEHICLE)
    assert r.status_code == 200 and r.json()["context"]["dashboard_enabled"]


def test_ask_endpoint_and_validation(ingested):
    c = ingested["client"]
    register(c)
    r = c.post("/api/manual/ask", json={"question": "What is the minimum front brake disc thickness?"})
    assert r.status_code == 200 and "30" in r.json()["answer"] and r.json()["citations"][0]["printed_page"] == "6-3-2"
    assert c.post("/api/manual/ask", json={"question": "x"}).status_code == 422
    assert c.post("/api/manual/ask", json={}).status_code == 422


def test_maintenance_evaluate_with_inline_profile(ingested):
    c = ingested["client"]; register(c)
    r = c.post("/api/maintenance/evaluate", json={"profile": {"model": "V8 Vantage", "measurements": {"rear_pad_lining_mm": 2}}})
    assert next(x for x in r.json()["recommendations"] if x["rule_id"] == "rear_pad_min_lining")["status"] == "URGENT_PROFESSIONAL_INSPECTION"


def test_troubleshooting_endpoint(ingested):
    register(ingested["client"])
    d = ingested["client"].post("/api/troubleshooting/ask", json={"symptoms": "squeaking noise from the rear brakes"}).json()
    assert any("binding" in c["statement"] for c in d["possible_causes"])
    assert d["citations"][d["possible_causes"][0]["citation"]]["printed_page"] == "6-5-4"
    d = ingested["client"].post("/api/troubleshooting/ask", json={"symptoms": "grinding noise when braking"}).json()
    assert d["possible_causes"] == [] and d["not_established_by_manual"] and d["safety_warnings"]


def test_sources_endpoints(ingested):
    c = ingested["client"]
    r = c.get("/api/sources/search", params={"q": "handbrake clicks", "limit": 3}).json()
    assert r["results"] and r["results"][0]["chunk"]["printed_page"] == "6-5-3"
    t = c.get("/api/sources/tables", params={"pdf_page": 2}).json()
    assert t and t[0]["rows"]
    p = c.get("/api/sources/page/2").json()
    assert p["meta"]["printed_page"] == "6-3-2" and p["chunks"]
    assert c.get("/api/sources/page/999").status_code == 404
    assert c.get("/api/sources/chunk/NOPE").status_code == 404


def test_system_status(ingested):
    s = ingested["client"].get("/api/system/status").json()
    assert s["ready"] and s["pdf"]["total_pages"] == 39 and s["counts"]["tables"] >= 30
    assert s["faiss_index"]["exists"] and s["sqlite_index"]["fts5"] and s["llm"]["provider"] == "none"
    assert s["embeddings"]["effective_backend"]


def test_upload_validation(ingested):
    c = ingested["client"]
    assert c.post("/api/ingestion/upload", files={"file": ("evil.txt", io.BytesIO(b"x"), "text/plain")}).status_code == 422
    assert c.post("/api/ingestion/upload", files={"file": ("fake.pdf", io.BytesIO(b"not a pdf"), "application/pdf")}).status_code == 422
    assert not (ingested["settings"].source_dir / "fake.pdf").exists()


def test_cors_headers(ingested):
    r = ingested["client"].options("/api/health", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"
    r = ingested["client"].get("/api/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_evaluation_suite_endpoint(ingested):
    r = ingested["client"].post("/api/evaluation/run").json()
    assert r["summary"]["total"] >= 25
    assert r["summary"]["pass_rate"] >= 0.9, [x for x in r["results"] if x["result"] != "PASS"]
    assert ingested["client"].get("/api/evaluation/latest").json()["summary"]["total"] == r["summary"]["total"]
    for x in r["results"]:
        assert {"question", "expected_answer", "actual_answer", "citation_correct", "result"} <= set(x)
