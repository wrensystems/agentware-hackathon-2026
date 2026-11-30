from __future__ import annotations

from starlette.testclient import TestClient

from habitat.app import build_habitat, create_app
from tests.support.harness import offline_settings


def test_connections_are_served_by_the_real_app(tmp_path, monkeypatch):
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "sleep.csv").write_text("date,sleep_hours\n2026-11-27,7.5\n", encoding="utf-8")
    monkeypatch.setenv("HABITAT_KNOWLEDGE_DIRS", str(notes))
    monkeypatch.delenv("HABITAT_WEATHER_LATLON", raising=False)
    habitat = build_habitat(offline_settings(tmp_path), mode="offline-demo")
    client = TestClient(create_app(habitat, supervisor=None))
    infos = {c["name"]: c for c in client.get("/api/connections").json()}
    assert infos["keenable"]["status"] == "simulated"
    assert infos["local-folder"]["status"] == "connected"
    r = client.post("/api/connections/local-folder/sync", json={})
    assert r.status_code == 200 and r.json()["result"]["records_added"] == 1
