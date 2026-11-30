"""Calendar organ: rules, effects, owner actions, events, state and seed. Offline and deterministic."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from habitat.contracts import CapabilityContext, Capability, Grant, K, Mission, Organ, Session
from habitat.organs.calendar import create_calendar
from habitat.store import Database

NOW = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)  # a Tuesday


class FakeLedger:
    def __init__(self):
        self.events: list[dict[str, Any]] = []

    def append(self, kind, *, mission_id=None, session_id=None, actor="habitat", data=None):
        self.events.append({"kind": kind, "mission_id": mission_id, "session_id": session_id, "actor": actor,
                            "data": data or {}})

    def world(self):
        return [e for e in self.events if e["kind"] == K.WORLD_CHANGED]


class Clock:
    def __init__(self, t=NOW):
        self.t = t

    def __call__(self):
        return self.t


def iso(dt: datetime) -> str:
    return dt.isoformat()


def h(days: float = 0, hours: float = 0) -> str:
    return iso(NOW + timedelta(days=days, hours=hours))


def mission(mid="mis_1", limits=None) -> Mission:
    return Mission(id=mid, responsibility="r", objective="o",
                   grant=Grant(capabilities=["calendar_add"], limits=limits or {}))


def ctx(m: Mission, key: str = "k1", sid: str = "ses_1") -> CapabilityContext:
    return CapabilityContext(session=Session(id=sid, mission_id=m.id, runtime="scripted", model="x"),
                             mission=m, call_id="call_1", idempotency_key=key)


from dataclasses import dataclass  # noqa: E402


@dataclass(frozen=True)
class NotApproved(CapabilityContext):
    approved: bool = False


@pytest.fixture
def env():
    db, ledger, clock = Database(), FakeLedger(), Clock()
    cal = create_calendar(db, ledger, now=clock)
    caps = {c.name: c for c in cal.capabilities()}
    return cal, caps, ledger, db, clock


def owner_add(cal, title, start, end, flexible=False):
    return cal.owner_act("add", {"title": title, "start": start, "end": end, "flexible": flexible})["event"]


def count(db):
    return db.one("SELECT COUNT(*) AS n FROM calendar_events")["n"]


def test_protocols_and_shape(env):
    cal, caps, *_ = env
    assert isinstance(cal, Organ)
    assert cal.name == "calendar" and cal.simulated is False
    assert "no external calendar" in cal.description.lower()
    assert set(caps) == {"calendar_list", "calendar_add", "calendar_move", "calendar_cancel"}
    for c in caps.values():
        assert isinstance(c, Capability)
        assert c.domain == "calendar" and c.simulated is False and callable(c.rule)
        assert c.input_schema["additionalProperties"] is False
        assert c.effectful is (c.name != "calendar_list")
    assert "owner" in caps["calendar_add"].description and "approve" in caps["calendar_add"].description


async def test_add_ok_and_receipt_and_event(env):
    cal, caps, ledger, db, _ = env
    m = mission()
    args = {"title": "Stretch break", "start": h(1), "end": h(1, 1)}
    assert caps["calendar_add"].rule(m, args) is None
    r = await caps["calendar_add"].execute(ctx(m), args)
    assert r.ok, r.error
    ev = r.content["event"]
    assert ev["created_by"] == "inhabitant:ses_1" and ev["status"] == "confirmed" and ev["flexible"] is False
    assert r.receipt.status == "completed" and r.receipt.external_ref == ev["id"]
    assert r.receipt.mission_id == "mis_1" and r.receipt.finished_at is not None
    w = ledger.world()
    assert len(w) == 1 and w[0]["actor"] == "inhabitant:ses_1"
    assert w[0]["data"]["organ"] == "calendar" and w[0]["data"]["simulated"] is False
    assert w[0]["data"]["change"] == "event_added" and w[0]["data"]["detail"]["event_id"] == ev["id"]


async def test_add_idempotent(env):
    cal, caps, ledger, db, _ = env
    m = mission()
    args = {"title": "Stretch break", "start": h(1), "end": h(1, 1)}
    r1 = await caps["calendar_add"].execute(ctx(m), args)
    # the rule allows the replay (it must not see the first copy as a conflict)
    assert caps["calendar_add"].rule(m, args) is None
    r2 = await caps["calendar_add"].execute(ctx(m), args)
    assert r2.ok and r2.content["event"]["id"] == r1.content["event"]["id"] and r2.content["replayed"]
    assert count(db) == 1 and len(ledger.world()) == 1


@pytest.mark.parametrize("args,reason", [
    ({"start": "tomorrow", "end": h(1)}, "ISO"),
    ({"start": "2026-12-02T10:00:00", "end": "2026-12-02T11:00:00"}, "timezone"),
    ({"start": h(1, 2), "end": h(1, 1)}, "after"),
    ({"start": h(1, 2), "end": h(1, 2)}, "after"),
    ({"start": h(1), "end": h(2, 1)}, "24"),
])
def test_invalid_time(env, args, reason):
    _, caps, *_ = env
    d = caps["calendar_add"].rule(mission(), {"title": "x", **args})
    assert d and not d.allow and d.rule == "calendar.invalid_time" and not d.needs_owner and reason in d.reason


def test_invalid_input(env):
    _, caps, *_ = env
    for bad in ({"title": "x" * 121, "start": h(1), "end": h(1, 1)}, {"start": h(1), "end": h(1, 1)},
                {"title": "x", "start": h(1), "end": h(1, 1), "colour": "red"},
                {"title": "x", "start": h(1), "end": h(1, 1), "notes": "n" * 1001}):
        d = caps["calendar_add"].rule(mission(), bad)
        assert d.rule == "calendar.invalid" and not d.needs_owner


def test_horizon(env):
    _, caps, *_ = env
    d = caps["calendar_add"].rule(mission(), {"title": "x", "start": h(0, -1), "end": h(0, 1)})
    assert d.rule == "calendar.horizon" and not d.needs_owner
    d = caps["calendar_add"].rule(mission(), {"title": "x", "start": h(61), "end": h(61, 1)})
    assert d.rule == "calendar.horizon"
    assert caps["calendar_add"].rule(mission(), {"title": "x", "start": h(59), "end": h(59, 1)}) is None
    m = mission(limits={"calendar": {"horizon_days": 3}})
    assert caps["calendar_add"].rule(m, {"title": "x", "start": h(4), "end": h(4, 1)}).rule == "calendar.horizon"


async def test_daily_limit_per_mission(env):
    _, caps, _, db, _ = env
    m = mission(limits={"calendar": {"max_adds": 2}})
    for i in range(2):
        r = await caps["calendar_add"].execute(ctx(m, key=f"k{i}"), {"title": f"t{i}", "start": h(1 + i), "end": h(1 + i, 1)})
        assert r.ok
    args = {"title": "t9", "start": h(5), "end": h(5, 1)}
    d = caps["calendar_add"].rule(m, args)
    assert d.rule == "calendar.daily_limit" and not d.needs_owner
    r = await caps["calendar_add"].execute(ctx(m, key="k9"), args)
    assert not r.ok and r.receipt.status == "denied" and r.receipt.detail["rule"] == "calendar.daily_limit"
    # another mission has its own count; default limit is 5
    assert caps["calendar_add"].rule(mission("mis_2"), args) is None
    m5 = mission("mis_5")
    for i in range(5):
        assert (await caps["calendar_add"].execute(ctx(m5, key=f"m5{i}"), {"title": f"u{i}", "start": h(10 + i), "end": h(10 + i, 1)})).ok
    assert caps["calendar_add"].rule(m5, {"title": "u9", "start": h(30), "end": h(30, 1)}).rule == "calendar.daily_limit"
    assert count(db) == 7


async def test_conflict_with_fixed_needs_owner(env):
    cal, caps, ledger, db, _ = env
    owner_add(cal, "Call with Tomasz", h(2, 5), h(2, 6))
    d = caps["calendar_add"].rule(mission(), {"title": "x", "start": h(2, 5.5), "end": h(2, 7)})
    assert d.rule == "calendar.conflict" and d.needs_owner is True and "Call with Tomasz" in d.reason
    assert h(2, 5) in d.reason


async def test_touching_intervals_do_not_overlap(env):
    cal, caps, *_ = env
    owner_add(cal, "Fixed", h(2, 5), h(2, 6))
    assert caps["calendar_add"].rule(mission(), {"title": "before", "start": h(2, 4), "end": h(2, 5)}) is None
    assert caps["calendar_add"].rule(mission(), {"title": "after", "start": h(2, 6), "end": h(2, 7)}) is None
    # a different timezone offset denoting an overlapping instant still conflicts
    plus1 = (NOW + timedelta(days=2, hours=5, minutes=30)).astimezone(timezone(timedelta(hours=1))).isoformat()
    assert caps["calendar_add"].rule(mission(), {"title": "tz", "start": plus1, "end": h(2, 8)}).rule == "calendar.conflict"


async def test_overlap_with_flexible_allowed_and_noted(env):
    cal, caps, *_ = env
    owner_add(cal, "Marsh walk", h(3), h(3, 2), flexible=True)
    args = {"title": "x", "start": h(3, 1), "end": h(3, 3)}
    assert caps["calendar_add"].rule(mission(), args) is None
    r = await caps["calendar_add"].execute(ctx(mission()), args)
    assert r.ok and r.content["overlaps_flexible"][0]["title"] == "Marsh walk" and "overlap_note" in r.content


async def test_cancelled_event_does_not_conflict(env):
    cal, caps, *_ = env
    e = owner_add(cal, "Swim", h(2), h(2, 1))
    cal.owner_act("cancel", {"event_id": e["id"]})
    assert caps["calendar_add"].rule(mission(), {"title": "x", "start": h(2), "end": h(2, 1)}) is None


async def test_move_rules(env):
    cal, caps, ledger, db, _ = env
    fixed = owner_add(cal, "Dentist", h(4), h(4, 1))
    flex = owner_add(cal, "Deep work", h(1), h(1, 3), flexible=True)
    m = mission()
    d = caps["calendar_move"].rule(m, {"event_id": "evt_nope", "start": h(1), "end": h(1, 1)})
    assert d.rule == "calendar.unknown_event" and not d.needs_owner
    d = caps["calendar_move"].rule(m, {"event_id": fixed["id"], "start": h(5), "end": h(5, 1)})
    assert d.rule == "calendar.owner_event" and d.needs_owner is True and "Dentist" in d.reason
    d = caps["calendar_move"].rule(m, {"event_id": flex["id"], "start": h(4, 0.5), "end": h(4, 2)})
    assert d.rule == "calendar.conflict" and d.needs_owner
    d = caps["calendar_move"].rule(m, {"event_id": flex["id"], "start": h(5), "end": h(4)})
    assert d.rule == "calendar.invalid_time"
    d = caps["calendar_move"].rule(m, {"event_id": flex["id"], "start": h(-1), "end": h(-1, 1)})
    assert d.rule == "calendar.horizon"
    # moving within its own old slot does not conflict with itself
    args = {"event_id": flex["id"], "start": h(1, 1), "end": h(1, 4)}
    assert caps["calendar_move"].rule(m, args) is None
    n = len(ledger.world())
    r = await caps["calendar_move"].execute(ctx(m), args)
    assert r.ok and r.content["event"]["start"] == h(1, 1) and r.receipt.external_ref == flex["id"]
    w = ledger.world()[n:]
    assert len(w) == 1 and w[0]["actor"] == "inhabitant:ses_1" and w[0]["data"]["change"] == "event_moved"
    # repeat: no change, no event
    r = await caps["calendar_move"].execute(ctx(m), args)
    assert r.ok and r.content["changed"] is False and len(ledger.world()) == n + 1


async def test_move_inhabitant_event_and_owner_move(env):
    cal, caps, ledger, *_ = env
    m = mission()
    r = await caps["calendar_add"].execute(ctx(m), {"title": "mine", "start": h(1), "end": h(1, 1)})
    eid = r.content["event"]["id"]
    assert caps["calendar_move"].rule(m, {"event_id": eid, "start": h(2), "end": h(2, 1)}) is None
    fixed = owner_add(cal, "Dentist", h(4), h(4, 1))
    # a context that says the request was not approved: execute refuses the needs_owner denial itself
    res = await caps["calendar_move"].execute(
        NotApproved(**ctx(m, key="mv").__dict__), {"event_id": fixed["id"], "start": h(5), "end": h(5, 1)})
    assert not res.ok and res.receipt.status == "denied" and res.receipt.detail["needs_owner"] is True
    assert next(e for e in cal.state()["events"] if e["id"] == fixed["id"])["start"] == h(4)
    out = cal.owner_act("move", {"event_id": fixed["id"], "start": h(6), "end": h(6, 1)})
    assert out["event"]["start"] == h(6)
    assert ledger.world()[-1]["actor"] == "owner"


async def test_execute_rechecks_non_approvable_rules(env):
    cal, caps, *_ = env
    r = await caps["calendar_move"].execute(ctx(mission()), {"event_id": "evt_nope", "start": h(1), "end": h(1, 1)})
    assert not r.ok and r.receipt.status == "denied" and r.receipt.detail["rule"] == "calendar.unknown_event"


async def test_cancel_rules_and_nothing_deleted(env):
    cal, caps, ledger, db, _ = env
    m = mission()
    owner = owner_add(cal, "Ansel's lunch", h(20), h(20, 2))
    d = caps["calendar_cancel"].rule(m, {"event_id": owner["id"], "reason": "clash"})
    assert d.rule == "calendar.owner_event" and d.needs_owner is True
    flex_owner = owner_add(cal, "Marsh walk", h(3), h(3, 1), flexible=True)
    assert caps["calendar_cancel"].rule(m, {"event_id": flex_owner["id"], "reason": "x"}).needs_owner
    assert caps["calendar_cancel"].rule(m, {"event_id": "evt_x", "reason": "x"}).rule == "calendar.unknown_event"
    r = await caps["calendar_add"].execute(ctx(m), {"title": "mine", "start": h(1), "end": h(1, 1)})
    eid = r.content["event"]["id"]
    assert caps["calendar_cancel"].rule(m, {"event_id": eid, "reason": "not needed"}) is None
    before = count(db)
    r = await caps["calendar_cancel"].execute(ctx(m, key="c"), {"event_id": eid, "reason": "not needed"})
    assert r.ok and r.content["event"]["status"] == "cancelled"
    assert ledger.world()[-1]["data"]["change"] == "event_cancelled"
    out = cal.owner_act("cancel", {"event_id": owner["id"], "reason": "postponed"})
    assert out["event"]["status"] == "cancelled" and ledger.world()[-1]["actor"] == "owner"
    assert count(db) == before
    lst = await caps["calendar_list"].execute(ctx(m, key="l"), {"start": h(0), "end": h(30)})
    assert all(e["status"] == "confirmed" for e in lst.content["events"])
    lst = await caps["calendar_list"].execute(ctx(m, key="l2"), {"start": h(0), "end": h(30), "include_cancelled": True})
    assert {e["id"] for e in lst.content["events"]} >= {eid, owner["id"]}


async def test_list(env):
    cal, caps, *_ = env
    owner_add(cal, "soon", h(1), h(1, 1))
    owner_add(cal, "later", h(20), h(20, 1))
    r = await caps["calendar_list"].execute(ctx(mission()), {})
    assert r.ok and [e["title"] for e in r.content["events"]] == ["soon"]
    assert r.content["now"] == iso(NOW) and "no external calendar" in r.content["note"]
    assert caps["calendar_list"].rule(mission(), {"start": h(0), "end": h(63)}).rule == "calendar.invalid_time"
    assert caps["calendar_list"].rule(mission(), {"start": h(0), "end": h(62)}) is None
    r = await caps["calendar_list"].execute(ctx(mission()), {"start": h(0), "end": h(70)})
    assert not r.ok


def test_owner_actions_validate(env):
    cal, *_ = env
    acts = cal.owner_actions()
    assert set(acts) == {"add", "move", "cancel", "set_flexible"}
    assert all("description" in a and a["args"]["type"] == "object" for a in acts.values())
    with pytest.raises(ValueError):
        cal.owner_act("delete", {})
    with pytest.raises(ValueError):
        cal.owner_act("add", {"title": "x", "start": h(1)})
    with pytest.raises(ValueError):
        cal.owner_act("add", {"title": "x", "start": h(1, 1), "end": h(1)})
    with pytest.raises(ValueError):
        cal.owner_act("move", {"event_id": "evt_none", "start": h(1), "end": h(1, 1)})


async def test_set_flexible_then_inhabitant_may_move(env):
    cal, caps, ledger, *_ = env
    e = owner_add(cal, "Read", h(2), h(2, 1))
    m = mission()
    assert caps["calendar_move"].rule(m, {"event_id": e["id"], "start": h(3), "end": h(3, 1)}).needs_owner
    cal.owner_act("set_flexible", {"event_id": e["id"], "flexible": True})
    assert ledger.world()[-1]["data"]["change"] == "event_flexibility_set"
    assert caps["calendar_move"].rule(m, {"event_id": e["id"], "start": h(3), "end": h(3, 1)}) is None


async def test_rules_do_not_mutate(env):
    cal, caps, ledger, db, _ = env
    cal.seed()
    snap = (db.query("SELECT * FROM calendar_events ORDER BY id"), len(ledger.events))
    snap = ([tuple(r) for r in snap[0]], snap[1])
    m = mission()
    eid = cal.state()["events"][0]["id"]
    for cap, args in [("calendar_add", {"title": "x", "start": h(1), "end": h(1, 1)}),
                      ("calendar_move", {"event_id": eid, "start": h(3), "end": h(3, 1)}),
                      ("calendar_cancel", {"event_id": eid, "reason": "r"}),
                      ("calendar_list", {})]:
        caps[cap].rule(m, args)
    assert ([tuple(r) for r in db.query("SELECT * FROM calendar_events ORDER BY id")], len(ledger.events)) == snap


def test_state_shape(env):
    cal, *_ = env
    owner_add(cal, "old", h(-10), h(-10, 1))
    owner_add(cal, "recent", h(-3), h(-3, 1))
    owner_add(cal, "b", h(2), h(2, 1))
    owner_add(cal, "a", h(1), h(1, 1))
    owner_add(cal, "far", h(70), h(70, 1))
    s = cal.state()
    assert set(s) == {"events", "horizon_days", "now"} and s["horizon_days"] == 60 and s["now"] == iso(NOW)
    assert [e["title"] for e in s["events"]] == ["recent", "a", "b"]
    keys = {"id", "title", "start", "end", "location", "notes", "flexible", "created_by", "status",
            "created_at", "updated_at"}
    assert all(set(e) == keys for e in s["events"])


def test_seed_idempotent_and_relative(env):
    cal, caps, ledger, db, clock = env
    cal.seed()
    n = count(db)
    cal.seed()
    assert count(db) == n and n >= 12
    rows = [dict(r) for r in db.query("SELECT * FROM calendar_events")]
    assert all(r["created_by"] == "owner" for r in rows)
    by = {r["title"]: r for r in rows}
    dl = by["Workshop paper deadline (submission closes)"]
    assert datetime.fromisoformat(dl["start"]).date() == (NOW + timedelta(days=11)).date() and not dl["flexible"]
    tom = by["Call with Tomasz Wren-Okafor"]
    assert datetime.fromisoformat(tom["start"]) == datetime(2026, 12, 3, 15, 0, tzinfo=timezone.utc)
    swims = sorted((r for r in rows if r["title"].startswith("Swim")), key=lambda r: r["start_ts"])
    assert all(datetime.fromisoformat(s["start"]).weekday() == 3 for s in swims)
    assert all(datetime.fromisoformat(s["start"]).strftime("%H:%M") == "18:30" for s in swims)
    assert [s["status"] for s in swims][-2:] == ["cancelled", "cancelled"] and not any(s["flexible"] for s in swims)
    flex = [r for r in rows if r["flexible"]]
    assert len(flex) >= 4 and all(NOW.date() <= datetime.fromisoformat(r["start"]).date() <= (NOW + timedelta(days=7)).date() for r in flex)
    assert sum(1 for r in flex if datetime.fromisoformat(r["start"]).hour >= 21) >= 2
    assert any("70th" in t for t in by) and "Dentist" in by
    # relative to a different now
    db2, clock2 = Database(), Clock(NOW + timedelta(days=100))
    cal2 = create_calendar(db2, FakeLedger(), now=clock2)
    cal2.seed()
    r2 = db2.one("SELECT start FROM calendar_events WHERE title LIKE 'Workshop%'")
    assert datetime.fromisoformat(r2["start"]).date() == (NOW + timedelta(days=111)).date()
