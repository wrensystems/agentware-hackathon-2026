"""Route tests. Starlette's TestClient needs httpx (not installed), so the app is driven over raw ASGI."""
from __future__ import annotations

import asyncio
import json
import re

import pytest
from starlette.applications import Starlette

from habitat.console import create_console_routes
from habitat.contracts.events import Event, K

from sample_trace import build_sample_trace


class FakeSub:
    def __init__(self, events):
        self._it = iter(events)
        self.closed = False

    def __aiter__(self):
        return self

    async def __anext__(self):
        try:
            return next(self._it)
        except StopIteration:
            raise StopAsyncIteration

    def close(self):
        self.closed = True


class FakeLedger:
    def __init__(self, events):
        self.events = events
        self.subs: list[FakeSub] = []

    def read(self, *, after_seq=0, mission_id=None, session_id=None, kinds=None, limit=None):
        out = [e for e in self.events if e.seq > after_seq]
        if mission_id:
            out = [e for e in out if e.mission_id == mission_id]
        return out[:limit] if limit else out

    def subscribe(self, *, after_seq=None):
        sub = FakeSub([e for e in self.events if e.seq > (after_seq or 0)])
        self.subs.append(sub)
        return sub


async def call(app, method, path, query="", body=b"", headers=None):
    sent = False
    out = {"status": None, "headers": {}, "body": b""}

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        await asyncio.Event().wait()  # client stays connected until the response ends

    async def send(msg):
        if msg["type"] == "http.response.start":
            out["status"] = msg["status"]
            out["headers"] = {k.decode(): v.decode() for k, v in msg["headers"]}
        elif msg["type"] == "http.response.body":
            out["body"] += msg.get("body", b"")

    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "path": path,
        "raw_path": path.encode(), "query_string": query.encode(), "root_path": "", "scheme": "http",
        "headers": [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()],
        "server": ("test", 80), "client": ("test", 1),
    }
    await app(scope, receive, send)
    return out


def make_app(*, mode="live", trace=True, reset=True, kill_log=None):
    ledger = FakeLedger(build_sample_trace())
    kill_log = kill_log if kill_log is not None else []

    async def kill(reason):
        kill_log.append(reason)
        return {"reason": reason, "sessions_revoked": ["s"], "calls_cancelled": [], "processes_terminated": [],
                "missions_released": [], "duration_ms": 12}

    resets = []
    routes = create_console_routes(
        ledger=ledger,
        state=lambda: {"mode": mode, "labels": ["SIMULATED INHABITANT"], "kill": {"engaged": False}},
        kill=kill,
        reset=(lambda: resets.append(1)) if reset else None,
        trace=(lambda: [e.model_dump(mode="json") for e in ledger.events]) if trace else None,
    )
    return Starlette(routes=routes), ledger, kill_log, resets


async def test_state_is_passed_through():
    app, *_ = make_app()
    r = await call(app, "GET", "/api/state")
    assert r["status"] == 200 and json.loads(r["body"])["labels"] == ["SIMULATED INHABITANT"]


async def test_api_events_filters():
    app, ledger, *_ = make_app()
    from sample_trace import B
    r = await call(app, "GET", "/api/events", "mission_id=" + B)
    rows = json.loads(r["body"])
    assert rows and all(e["mission_id"] == B for e in rows)
    r = await call(app, "GET", "/api/events", "after=10&limit=3")
    rows = json.loads(r["body"])
    assert [e["seq"] for e in rows] == [11, 12, 13]


async def test_sse_emits_ids_and_replays_from_after():
    app, ledger, *_ = make_app()
    r = await call(app, "GET", "/events", "after=5")
    assert r["headers"]["content-type"].startswith("text/event-stream")
    text = r["body"].decode()
    ids = [int(m) for m in re.findall(r"^id: (\d+)$", text, re.M)]
    assert ids == [e.seq for e in ledger.events if e.seq > 5]
    first = re.search(r"^data: (.+)$", text, re.M).group(1)
    assert Event.model_validate_json(first).seq == 6
    assert ledger.subs[0].closed


async def test_sse_uses_last_event_id_header():
    app, ledger, *_ = make_app()
    r = await call(app, "GET", "/events", headers={"Last-Event-ID": "70"})
    ids = [int(m) for m in re.findall(r"^id: (\d+)$", r["body"].decode(), re.M)]
    assert ids and ids[0] == 71


async def test_kill_awaits_callback_and_returns_report():
    app, _, log, _ = make_app()
    r = await call(app, "POST", "/api/kill", body=json.dumps({"reason": "because"}).encode())
    assert r["status"] == 200 and json.loads(r["body"])["duration_ms"] == 12
    r = await call(app, "POST", "/api/kill")  # no body
    assert r["status"] == 200
    assert log == ["because", "console kill switch"]


async def test_kill_reset():
    app, _, _, resets = make_app()
    assert (await call(app, "POST", "/api/kill/reset"))["status"] == 200 and resets == [1]
    app2, *_ = make_app(reset=False)
    assert (await call(app2, "POST", "/api/kill/reset"))["status"] == 404


async def test_trace_only_in_replay_mode():
    live, *_ = make_app(mode="live")
    assert (await call(live, "GET", "/api/trace"))["status"] == 404
    replay, ledger, *_ = make_app(mode="replay")
    r = await call(replay, "GET", "/api/trace")
    assert r["status"] == 200 and len(json.loads(r["body"])) == len(ledger.events)
    no_trace, *_ = make_app(mode="replay", trace=False)
    assert (await call(no_trace, "GET", "/api/trace"))["status"] == 404


async def test_index_is_offline_html():
    app, *_ = make_app()
    r = await call(app, "GET", "/")
    html = r["body"].decode()
    assert r["status"] == 200 and "<html" in html
    assert "http://" not in html and "https://" not in html
    assert not re.search(r"""(src|href)\s*=\s*["']?//""", html)
    assert "@import" not in html


def test_sample_trace_validates_and_covers_every_kind():
    events = build_sample_trace()
    for e in events:
        Event.model_validate(e.model_dump(mode="json"))
    kinds = {v for k, v in vars(K).items() if k.isupper() and isinstance(v, str)}
    assert kinds <= {e.kind for e in events}
    assert [e.seq for e in events] == list(range(1, len(events) + 1))
