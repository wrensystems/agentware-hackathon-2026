from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import httpx2
import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient

from habitat.connectors import build_registry, create_routes
from habitat.connectors._folder import FolderConnector, split_frontmatter
from habitat.connectors._health import parse_long_csv
from habitat.contracts.connectors import INFO_KEYS, ConnectionStatus
from habitat.ledger import open_ledger
from habitat.life import create_life
from habitat.memory import create_memory
from habitat.store import Database

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)


def make_habitat(web_provider: str = "fixture", key: str | None = None) -> SimpleNamespace:
    db = Database()
    ledger = open_ledger(db)
    memory = create_memory(db, ledger)
    life = create_life(db, ledger, memory, now=lambda: NOW)
    settings = SimpleNamespace(web_provider=web_provider, keenable_api_key=key, home=Path("."))
    return SimpleNamespace(db=db, ledger=ledger, memory=memory, organs={"life": life}, settings=settings)


def all_ledger_text(h) -> str:
    return json.dumps([e.data for e in h.ledger.read()], default=str)


# ------------------------------------------------------------------------------------------- registry / API

def test_registry_lists_every_connector_in_the_info_shape():
    h = make_habitat()
    reg = build_registry(h, env={})
    infos = reg.list()
    names = [i["name"] for i in infos]
    for expected in ("keenable", "local-folder", "health-import", "open-meteo", "home-assistant",
                     "activitywatch", "external-mcp", "google-calendar", "google-tasks"):
        assert expected in names
    statuses = {s.value for s in ConnectionStatus}
    for i in infos:
        assert tuple(sorted(i)) == tuple(sorted(INFO_KEYS))
        assert i["status"] in statuses
        assert i["access"] in ("read", "read-write", "none")
        for a in i["actions"]:
            assert set(a) == {"name", "label", "args", "destructive"}
            for ar in a["args"]:
                assert set(ar) == {"name", "label", "type", "required"}


def test_planned_entries_have_no_actions():
    reg = build_registry(make_habitat(), env={})
    planned = [i for i in reg.list() if i["status"] == "planned"]
    # Three are always planned; the two Google entries are planned only when the Google connector package is absent.
    assert {"home-assistant", "activitywatch", "external-mcp"} <= {i["name"] for i in planned}
    assert all(not i["actions"] and i["requires"] and i["summary"] for i in planned)
    with pytest.raises(KeyError):
        reg.act("home-assistant", "sync", {})


def test_keenable_reports_fixture_as_simulated_and_never_the_key():
    h = make_habitat("fixture")
    k = build_registry(h, env={}).get("keenable").info()
    assert k["status"] == "simulated" and k["simulated"] is True
    h2 = make_habitat("auto", key="secret-value-123")
    reg = build_registry(h2, env={})
    k2 = reg.get("keenable").info()
    assert k2["status"] == "connected" and k2["detail"]["Keenable API key configured"] == "yes"
    result = reg.act("keenable", "check", {})
    assert result["keyed"] is True
    assert "secret-value-123" not in json.dumps(k2) + json.dumps(result) + all_ledger_text(h2)


def test_api_list_act_and_errors():
    h = make_habitat()
    app = Starlette(routes=create_routes(h))
    client = TestClient(app)
    r = client.get("/api/connections")
    assert r.status_code == 200 and any(c["name"] == "keenable" for c in r.json())
    r = client.post("/api/connections/keenable/check", json={})
    assert r.status_code == 200 and r.json()["connection"]["name"] == "keenable" and "result" in r.json()
    assert client.post("/api/connections/nope/check", json={}).status_code == 404
    assert client.post("/api/connections/keenable/delete", json={}).status_code == 400
    assert client.post("/api/connections/activitywatch/sync", json={}).status_code == 400
    assert any(e.data.get("connector") == "keenable" for e in h.ledger.read())


# ------------------------------------------------------------------------------------------- local folder

def test_no_roots_is_available_with_requires():
    i = build_registry(make_habitat(), env={}).get("local-folder").info()
    assert i["status"] == "available" and i["actions"] == []
    assert "HABITAT_KNOWLEDGE_DIRS" in i["requires"][0]


def _snapshot(root: Path) -> dict[str, tuple[int, float]]:
    return {str(p): (p.stat().st_size, p.stat().st_mtime) for p in root.rglob("*")}


def test_folder_sync_ingests_dedupes_skips_and_never_writes(tmp_path):
    root = tmp_path / "Notes"
    (root / "journal").mkdir(parents=True)
    (root / ".obsidian").mkdir()
    (root / ".obsidian" / "workspace.json").write_text('{"x": 1}', encoding="utf-8")
    (root / "journal" / "2026-11-28.md").write_text(
        "---\ntags: [journal, calm]\n---\n# 2026-11-28\nSlept badly, walked by the river in the afternoon.\n",
        encoding="utf-8")
    (root / "sleep.csv").write_text("date,sleep_hours\n2026-11-27,7.5\n2026-11-28,6.0\n", encoding="utf-8")
    (root / "photo.png").write_bytes(b"\x89PNG")
    (root / "huge.md").write_text("x" * 5000, encoding="utf-8")
    h = make_habitat()
    reg = build_registry(h, env={"HABITAT_KNOWLEDGE_DIRS": str(root)})
    folder = reg.get("local-folder")
    folder._max_bytes = 4000
    assert folder.info()["status"] == "connected"
    before = _snapshot(root)
    first = reg.act("local-folder", "sync", {})
    assert first["new"] == 2 and first["records_added"] >= 3
    reasons = {s["file"]: s["reason"] for s in first["skipped_files"]}
    assert reasons["photo.png"] == "unsupported type"
    assert "huge.md" in reasons
    assert not any(".obsidian" in f for f in reasons)
    second = reg.act("local-folder", "sync", {})
    assert second["new"] == 0 and second["unchanged"] == 2 and second["records_added"] == 0
    assert _snapshot(root) == before
    sources = {r.source for r in h.memory.query(since=datetime(2000, 1, 1, tzinfo=timezone.utc), limit=100)}
    assert "folder:Notes/sleep.csv" in sources
    ledger = all_ledger_text(h)
    assert "walked by the river" not in ledger and "7.5" not in ledger


def test_folder_refuses_symlink_outside_root(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "secret.md"
    outside.write_text("# outside\nprivate\n", encoding="utf-8")
    try:
        os.symlink(outside, root / "link.md")
        os.symlink(tmp_path, root / "linkdir", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not permitted on this machine")
    h = make_habitat()
    f = FolderConnector([root], db=h.db, life=h.organs["life"])
    out = f.sync()
    assert out["new"] == 0
    assert any(s["file"] == "link.md" for s in out["skipped_files"])


def test_folder_relative_roots_are_ignored():
    h = make_habitat()
    f = FolderConnector.from_env({"HABITAT_KNOWLEDGE_DIRS": "relative/path"}, db=h.db, life=h.organs["life"])
    assert f.info()["status"] == "available"


def test_frontmatter_tags():
    tags, body = split_frontmatter("---\ntitle: x\ntags:\n  - dream\n  - '#lucid'\n---\nbody\n")
    assert tags == ["dream", "lucid"] and body == "body\n"


# ------------------------------------------------------------------------------------------- health import

LONG = """date,metric,value,unit,source
2026-11-27,sleep_hours,7.2,h,garmin
2026-11-27,resting_hr,58,bpm,garmin
2026-11-28,steps,9000,steps,phone
2026-11-28,steps,abc,steps,phone
2026-11-28,unknown_metric,1,x,phone
2026-11-28,resting_hr,58,kg,garmin
bad-date,steps,100,steps,phone
2026-11-29,caffeine_mg
"""


def test_long_csv_parsing_reports_bad_rows():
    groups, bad, diags = parse_long_csv("h.csv", LONG)
    assert set(groups) == {"garmin", "phone"}
    assert groups["garmin"]["2026-11-27"] == {"sleep_hours": "7.2", "resting_hr": "58"}
    assert bad == 4 and len(diags) >= 4


def test_health_import_long_csv_through_life():
    h = make_habitat()
    reg = build_registry(h, env={})
    out = reg.act("health-import", "import", {"filename": "export.csv", "content": LONG})
    assert out["format"] == "long-csv" and out["records_added"] == 3
    assert out["bad_rows"] == 5          # 4 malformed rows + the unreadable date rejected by the life organ
    assert reg.get("health-import").info()["status"] == "available"
    with pytest.raises(ValueError):
        reg.act("health-import", "import", {"filename": "", "content": "x"})
    assert "7.2" not in all_ledger_text(h)


def test_health_import_passes_life_formats_through():
    h = make_habitat()
    reg = build_registry(h, env={})
    out = reg.act("health-import", "import", {"filename": "../../sleep.csv", "content": "date,sleep_hours\n2026-11-27,7\n"})
    assert out["format"] == "life" and out["records_added"] == 1


# ------------------------------------------------------------------------------------------- open-meteo

def test_open_meteo_unset_is_available():
    i = build_registry(make_habitat(), env={}).get("open-meteo").info()
    assert i["status"] == "available" and i["actions"] == []


def test_open_meteo_sync_with_fake_transport():
    seen = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen["url"] = str(request.url)
        return httpx2.Response(200, json={"daily": {
            "time": ["2026-11-30", "2026-12-01"], "temperature_2m_max": [9.1, 8.0],
            "temperature_2m_min": [2.0, 1.5], "precipitation_sum": [0.0, 3.2],
            "sunrise": ["2026-11-30T07:55", "2026-12-01T07:56"], "sunset": ["2026-11-30T16:05", "2026-12-01T16:04"]}})

    h = make_habitat()
    reg = build_registry(h, env={"HABITAT_WEATHER_LATLON": "51.5,-0.12"}, weather_transport=httpx2.MockTransport(handler))
    assert reg.get("open-meteo").info()["status"] == "experimental"
    out = reg.act("open-meteo", "sync", {})
    assert out["ok"] and out["days"] == 2
    assert "api.open-meteo.com" in seen["url"]
    assert "2026-12-01" in reg.get("open-meteo").info()["detail"]
    assert "51.5" not in all_ledger_text(h)


def test_open_meteo_failure_is_error_status():
    h = make_habitat()
    reg = build_registry(h, env={"HABITAT_WEATHER_LATLON": "51.5,-0.12"},
                         weather_transport=httpx2.MockTransport(lambda r: httpx2.Response(500)))
    out = reg.act("open-meteo", "sync", {})
    assert out["ok"] is False and reg.get("open-meteo").info()["status"] == "error"
