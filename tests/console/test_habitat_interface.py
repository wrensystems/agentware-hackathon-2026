"""The owner's interface (/), the activity monitor (/activity), and the development stub of docs/API.md.

The stub is checked against the contract models so the interface is built against the shapes the real
composition root must serve. Driven over raw ASGI (httpx is not installed)."""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

import pytest

from habitat.contracts.conversation import Message, Thread
from habitat.contracts.events import Event, K
from habitat.contracts.memory import MemoryRecord
from habitat.contracts.missions import Grant, Mission

from stub_api import build_app

STATIC = Path(__file__).resolve().parents[2] / "src" / "habitat" / "console" / "static"


async def call(app, method, path, query="", body=None):
    raw = json.dumps(body).encode() if body is not None else b""
    sent = False
    out = {"status": None, "body": b""}

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": raw, "more_body": False}
        await asyncio.Event().wait()

    async def send(msg):
        if msg["type"] == "http.response.start":
            out["status"] = msg["status"]
        elif msg["type"] == "http.response.body":
            out["body"] += msg.get("body", b"")

    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "path": path,
             "raw_path": path.encode(), "query_string": query.encode(), "root_path": "", "scheme": "http",
             "headers": [(b"content-type", b"application/json")], "server": ("test", 80), "client": ("test", 1)}
    await app(scope, receive, send)
    return out


async def get(app, path, query=""):
    r = await call(app, "GET", path, query)
    assert r["status"] == 200, (path, r["status"], r["body"][:200])
    return json.loads(r["body"])


@pytest.fixture
def app():
    return build_app()


EXTERNAL = re.compile(r"""(?:src|href)\s*=\s*["']?\s*(?:https?:)?//|url\(\s*["']?\s*(?:https?:)?//|@import""", re.I)


@pytest.mark.parametrize("name", ["habitat.html", "index.html"])
def test_pages_reference_nothing_external(name):
    html = (STATIC / name).read_text(encoding="utf-8")
    assert not EXTERNAL.search(html)
    assert "http://" not in html and "https://" not in html


async def test_root_serves_the_habitat_and_activity_serves_the_monitor(app):
    root = await call(app, "GET", "/")
    activity = await call(app, "GET", "/activity")
    assert root["status"] == 200 and activity["status"] == 200
    assert root["body"].decode() == (STATIC / "habitat.html").read_text(encoding="utf-8")
    assert activity["body"].decode() == (STATIC / "index.html").read_text(encoding="utf-8")
    assert 'href="/activity"' in root["body"].decode()
    assert 'href="/"' in activity["body"].decode()


async def test_stub_conversation_shapes(app):
    threads = await get(app, "/api/threads")
    assert {t["kind"] for t in threads} == {"conversation", "notices"}
    for t in threads:
        Thread.model_validate({k: v for k, v in t.items() if k != "last"})
        if t["last"]:
            Message.model_validate(t["last"])
    conv = next(t for t in threads if t["kind"] == "conversation")
    detail = await get(app, f"/api/threads/{conv['id']}")
    Thread.model_validate(detail["thread"])
    msgs = [Message.model_validate(m) for m in detail["messages"]]
    assert {m.runtime for m in msgs if m.role == "inhabitant"} >= {"openai-agents", "pydantic-ai"}

    r = await call(app, "POST", f"/api/threads/{conv['id']}/messages", body={"text": "Turn on the desk lamp"})
    posted = json.loads(r["body"])
    assert Message.model_validate(posted["message"]).role == "owner" and posted["mission_id"]
    events = [Event.model_validate(e) for e in await get(app, "/api/events")]
    assert any(e.kind == K.OWNER_SAID and e.mission_id == posted["mission_id"] for e in events)
    await call(app, "POST", "/api/kill", body={"reason": "end of test"})  # cancels the simulated turn
    assert (await call(app, "POST", "/api/conversation/runtime", body={"runtime": "pydantic-ai"}))["status"] == 200
    assert (await get(app, "/api/state"))["conversation_runtime"] == "pydantic-ai"


async def test_stub_memory_shapes_and_revision(app):
    rows = [MemoryRecord.model_validate(r) for r in await get(app, "/api/memory", "status=active,proposed,superseded&limit=500")]
    assert {r.kind for r in rows} == {"observation", "self_report", "interpretation", "outcome", "source"}
    assert any(r.superseded_by for r in rows)
    domains = await get(app, "/api/memory/domains")
    assert {"domain", "count", "proposed", "latest"} <= set(domains[0])
    proposed = [r for r in rows if r.status == "proposed"]
    accepted = MemoryRecord.model_validate(json.loads((await call(app, "POST", f"/api/memory/{proposed[0].id}/accept"))["body"]))
    assert accepted.status == "active"
    stated = json.loads((await call(app, "POST", "/api/memory", body={"domain": "preference", "subject": "preference:tea", "statement": "Green tea after lunch."}))["body"])
    assert MemoryRecord.model_validate(stated).source == "owner"
    ing = json.loads((await call(app, "POST", "/api/ingest", body={"filename": "j.md", "content": "one\ntwo"}))["body"])
    assert ing["added"] == 2 and len(ing["records"]) == 2


def test_stub_owner_actions_match_the_real_organs():
    """The interface's one-click controls use these action names; the stub must not drift from the organs."""
    from habitat.ledger import open_ledger
    from habitat.organs.calendar import create_calendar
    from habitat.organs.home import create_home
    from habitat.organs.tasks import create_tasks
    from habitat.store import Database
    from stub_api import Stub

    db = Database()
    ledger = open_ledger(db)
    real = {o.name: set(o.owner_actions()) for o in (f(db, ledger) for f in (create_calendar, create_tasks, create_home))}
    stub = {o["name"]: set(o["owner_actions"]) for o in Stub().world()["organs"] if o["name"] in real}
    assert stub == real


async def test_stub_world_actions_emit_world_changed(app):
    organs = {o["name"]: o for o in (await get(app, "/api/world"))["organs"]}
    assert organs["home"]["simulated"] is True and organs["home"]["state"]["simulated"] is True
    before = len(await get(app, "/api/events"))
    r = await call(app, "POST", "/api/world/home/set", body={"device": "study_lamp", "setting": "on", "value": True})
    assert r["status"] == 200 and json.loads(r["body"])["state"]["on"] is True
    r = await call(app, "POST", "/api/world/tasks/add", body={"title": "Water the plants", "due": "2026-12-01"})
    task = json.loads(r["body"])
    await call(app, "POST", "/api/world/tasks/complete", body={"task_id": task["id"]})
    new = [Event.model_validate(e) for e in (await get(app, "/api/events"))[before:]]
    changed = [e for e in new if e.kind == K.WORLD_CHANGED]
    assert [e.data["change"] for e in changed] == ["device_set", "task_added", "task_updated"]
    assert all(e.actor == "owner" for e in changed)
    assert changed[0].data["detail"] == {"device": "study_lamp", "setting": "on", "from": False, "to": True}
    assert changed[0].data["simulated"] is True and changed[1].data["detail"]["task_id"] == task["id"]
    assert (await call(app, "POST", "/api/world/home/set", body={"device": "nope", "setting": "on", "value": 1}))["status"] == 400


async def test_recorded_live_trace_replays_into_threads_and_approvals():
    """traces/live/07 (real model-backed turns, a runtime change, a refusal and an approval) loads into the stub
    as threads, messages and approvals with the contract shapes the interface renders."""
    from stub_api import Stub

    trace = Path(__file__).resolve().parents[2] / "traces" / "live" / \
        "07-conversation-across-domains-runtime-change-approval-and-checkins.jsonl"
    stub = Stub()
    assert stub.load_trace(trace) > 700
    app = build_app(stub)
    threads = await get(app, "/api/threads")
    recorded = next(t for t in threads if t["title"] == "Recorded conversation")
    msgs = [Message.model_validate(m) for m in (await get(app, f"/api/threads/{recorded['id']}"))["messages"]]
    assert [m.role for m in msgs].count("owner") == 2 and msgs[-1].role == "habitat"
    assert {m.runtime for m in msgs if m.role == "inhabitant"} == {"openai-agents", "reference"}
    notices = next(t for t in threads if t["kind"] == "notices")
    assert len((await get(app, f"/api/threads/{notices['id']}"))["messages"]) >= 2
    used = [a for a in await get(app, "/api/approvals") if a["state"] == "used"]
    assert used and used[0]["outcome"] == "carried out" and used[0]["session_id"]


async def test_stub_authority_shapes(app):
    for m in await get(app, "/api/missions"):
        Mission.model_validate(m)
    for r in await get(app, "/api/responsibilities"):
        Grant.model_validate(r["grant"])
        assert set(r["missions"]) == {"pending", "claimed", "completed", "failed", "blocked"}
    caps = await get(app, "/api/capabilities")
    assert any(c["simulated"] for c in caps) and any(c["effectful"] for c in caps)
    pending = await get(app, "/api/approvals", "state=pending")
    assert pending and pending[0]["state"] == "pending"
    await call(app, "POST", "/api/kill", body={})  # so approving does not start a simulated follow-up
    r = await call(app, "POST", f"/api/approvals/{pending[0]['id']}/deny")
    assert json.loads(r["body"])["state"] == "denied"
    assert await get(app, "/api/approvals", "state=pending") == []
