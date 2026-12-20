import shutil
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.config import Settings  # noqa: E402
from backend.main import create_app  # noqa: E402

PDF = ROOT / "data" / "source" / "aston-martin-manual_brakes.pdf"
SUPPLEMENT = ROOT / "data" / "optional" / "brake_schedule_supplement.pdf"


def make_settings(tmp: Path, pdfs: list[Path]) -> Settings:
    s = Settings(data_dir=tmp, llm_provider="none")
    s.ensure_dirs()
    for p in pdfs:
        shutil.copy(p, s.source_dir / p.name)
    return s


@pytest.fixture(scope="session")
def ingested(tmp_path_factory):
    """One real ingestion of the brake PDF shared by all tests (takes ~30 s)."""
    if not PDF.exists():
        pytest.skip("Brake PDF not found in data/source/")
    s = make_settings(tmp_path_factory.mktemp("brake_data"), [PDF])
    app = create_app(s)
    client = TestClient(app)
    r = client.post("/api/ingestion/process", json={"force": True})
    assert r.status_code == 200, r.text
    return {"settings": s, "app": app, "client": client, "state": app.state.brake, "result": r.json()}


@pytest.fixture(scope="session")
def with_schedule(tmp_path_factory):
    if not (PDF.exists() and SUPPLEMENT.exists()):
        pytest.skip("PDF or schedule supplement missing")
    s = make_settings(tmp_path_factory.mktemp("brake_data_sched"), [PDF, SUPPLEMENT])
    app = create_app(s)
    client = TestClient(app)
    assert client.post("/api/ingestion/process", json={"force": True}).status_code == 200
    return {"settings": s, "client": client, "state": app.state.brake}
