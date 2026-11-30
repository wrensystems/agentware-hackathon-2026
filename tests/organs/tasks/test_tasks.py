"""Tasks organ: rules, effects, owner actions, events, state and seed. Offline and deterministic."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any

import pytest

from habitat.contracts import Capability, CapabilityContext, Grant, K, Mission, Organ, Session
from habitat.organs.tasks import create_tasks
from habitat.store import Database

NOW = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
TODAY = NOW.date()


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


@dataclass(frozen=True)
class NotApproved(CapabilityContext):
    approved: bool = False


def d(days: int) -> str:
    return (TODAY + timedelta(days=days)).isoformat()


def mission(mid="mis_1", limits=None) -> Mission:
    return Mission(id=mid, responsibility="r", objective="o",
                   grant=Grant(capabilities=["task_add"], limits=limits or {}))


def ctx(m: Mission, key: str = "k1", sid: str = "ses_1") -> CapabilityContext:
    return CapabilityContext(session=Session(id=sid, mission_id=m.id, runtime="scripted", model="x"),
                             mission=m, call_id="call_1", idempotency_key=key)


@pytest.fixture
def env():
    db, ledger, clock = Database(), FakeLedger(), Clock()
    org = create_tasks(db, ledger, now=clock)
    caps = {c.name: c for c in org.capabilities()}
    return org, caps, ledger, db, clock


def count(db):
    return db.one("SELECT COUNT(*) AS n FROM tasks_items")["n"]


def owner_task(org, title="Owner task", **kw):
    return org.owner_act("add", {"title": title, **kw})["task"]


async def inhabitant_task(caps, m, title="Mine", key="ka"):
    r = await caps["task_add"].execute(ctx(m, key=key), {"title": title})
    assert r.ok, r.error
    return r.content["task"]


def test_protocols_and_shape(env):
    org, caps, *_ = env
    assert isinstance(org, Organ) and org.name == "tasks" and org.simulated is False
    assert "no external task" in org.description.lower()
    assert set(caps) == {"task_list", "task_add", "task_update"}
    for c in caps.values():
        assert isinstance(c, Capability) and c.domain == "tasks" and c.simulated is False and callable(c.rule)
        assert c.input_schema["additionalProperties"] is False
        assert c.effectful is (c.name != "task_list")
    assert "approve" in caps["task_update"].description


async def test_add_ok_receipt_event(env):
    org, caps, ledger, db, _ = env
    m = mission()
    args = {"title": "Check the citation", "due": d(3), "priority": 1, "notes": "n"}
    assert caps["task_add"].rule(m, args) is None
    r = await caps["task_add"].execute(ctx(m), args)
    assert r.ok
    t = r.content["task"]
    assert t["created_by"] == "inhabitant:ses_1" and t["due"] == d(3) and t["priority"] == 1 and t["status"] == "open"
    assert r.receipt.status == "completed" and r.receipt.external_ref == t["id"]
    w = ledger.world()
    assert len(w) == 1 and w[0]["actor"] == "inhabitant:ses_1"
    assert w[0]["data"] == {"organ": "tasks", "change": "task_added", "simulated": False,
                            "detail": {"task_id": t["id"], "title": "Check the citation", "due": d(3)}}


async def test_add_idempotent(env):
    org, caps, ledger, db, _ = env
    m = mission(limits={"tasks": {"max_adds": 1}})
    args = {"title": "Once"}
    r1 = await caps["task_add"].execute(ctx(m), args)
    assert caps["task_add"].rule(m, args) is None  # the replay is allowed even at the limit
    r2 = await caps["task_add"].execute(ctx(m), args)
    assert r2.ok and r2.content["replayed"] and r2.content["task"]["id"] == r1.content["task"]["id"]
    assert count(db) == 1 and len(ledger.world()) == 1


@pytest.mark.parametrize("args", [
    {"title": "x" * 161}, {"title": ""}, {"title": "  "}, {"notes": "x"}, {"title": "x", "due": "next week"},
    {"title": "x", "priority": 4}, {"title": "x", "priority": 0}, {"title": "x", "priority": True},
    {"title": "x", "notes": "n" * 1001}, {"title": "x", "owner": "me"},
])
def test_add_invalid(env, args):
    _, caps, *_ = env
    dec = caps["task_add"].rule(mission(), args)
    assert dec.rule == "tasks.invalid" and not dec.needs_owner


async def test_daily_limit(env):
    _, caps, _, db, _ = env
    m = mission()
    for i in range(8):
        assert (await caps["task_add"].execute(ctx(m, key=f"k{i}"), {"title": f"t{i}"})).ok
    dec = caps["task_add"].rule(m, {"title": "t9"})
    assert dec.rule == "tasks.daily_limit" and not dec.needs_owner
    r = await caps["task_add"].execute(ctx(m, key="k9"), {"title": "t9"})
    assert not r.ok and r.receipt.status == "denied"
    assert caps["task_add"].rule(mission("mis_2"), {"title": "t9"}) is None
    m2 = mission("mis_3", limits={"tasks": {"max_adds": 2}})
    for i in range(2):
        await caps["task_add"].execute(ctx(m2, key=f"j{i}"), {"title": f"j{i}"})
    assert caps["task_add"].rule(m2, {"title": "j9"}).rule == "tasks.daily_limit"
    assert count(db) == 10


async def test_update_rules(env):
    org, caps, ledger, db, _ = env
    m = mission()
    own = owner_task(org, "Reply to reviewer 2", due=d(6))
    mine = await inhabitant_task(caps, m)
    u = caps["task_update"].rule
    assert u(m, {"task_id": "tsk_nope", "priority": 1}).rule == "tasks.unknown_task"
    assert u(m, {"task_id": own["id"]}).rule == "tasks.invalid"
    assert u(m, {"task_id": own["id"], "due": "soon"}).rule == "tasks.invalid"
    # due / priority / notes: free on an inhabitant's task; on the owner's own task they need the owner
    assert u(m, {"task_id": mine["id"], "due": d(7), "priority": 1, "notes": "draft ready"}) is None
    assert u(m, {"task_id": mine["id"], "due": None}) is None
    for change in ({"due": d(7)}, {"priority": 1}, {"notes": "draft ready"}, {"due": None}):
        dec = u(m, {"task_id": own["id"], **change})
        assert dec.rule == "tasks.owner_task" and dec.needs_owner is True, change
    assert u(m, {"task_id": own["id"], "due": d(6), "priority": 2}) is None   # restating current values: no change
    # owner's task done -> needs owner
    dec = u(m, {"task_id": own["id"], "status": "done"})
    assert dec.rule == "tasks.owner_task" and dec.needs_owner is True and "Reply to reviewer 2" in dec.reason
    # dropped -> needs owner, on any task
    assert u(m, {"task_id": own["id"], "status": "dropped"}).needs_owner
    dec = u(m, {"task_id": mine["id"], "status": "dropped"})
    assert dec.rule == "tasks.owner_task" and dec.needs_owner
    # inhabitant task done: fine; and back to open
    assert u(m, {"task_id": mine["id"], "status": "done"}) is None
    # status unchanged is not a status change
    assert u(m, {"task_id": own["id"], "status": "open"}) is None


async def test_update_effects_and_events(env):
    org, caps, ledger, db, _ = env
    m = mission()
    own = owner_task(org, "Owner's", due=d(6))
    mine = await inhabitant_task(caps, m)
    n = len(ledger.world())
    r = await caps["task_update"].execute(ctx(m, key="u0"), {"task_id": own["id"], "due": d(8), "priority": 1})
    assert not r.ok and r.receipt.detail["rule"] == "tasks.owner_task"     # the owner's task: not without them
    approved = CapabilityContext(**{**ctx(m, key="u1").__dict__, "owner_approved": True})
    r = await caps["task_update"].execute(approved, {"task_id": own["id"], "due": d(8), "priority": 1})
    assert r.ok and r.content["task"]["due"] == d(8) and r.content["changed"] == ["due", "priority"]
    w = ledger.world()[n:]
    assert len(w) == 1 and w[0]["actor"] == "inhabitant:ses_1" and w[0]["data"]["detail"]["changes"]["due"] == [d(6), d(8)]
    r = await caps["task_update"].execute(ctx(m, key="u1"), {"task_id": own["id"], "due": d(8), "priority": 1})
    assert r.ok and r.content["changed"] == [] and len(ledger.world()) == n + 1
    r = await caps["task_update"].execute(ctx(m, key="u2"), {"task_id": mine["id"], "status": "done"})
    assert r.ok and r.content["task"]["status"] == "done" and r.content["task"]["completed_at"] == NOW.isoformat()
    r = await caps["task_update"].execute(ctx(m, key="u3"), {"task_id": mine["id"], "due": d(2)})
    assert r.ok and r.content["task"]["due"] == d(2)
    r = await caps["task_update"].execute(ctx(m, key="u4"), {"task_id": mine["id"], "due": None})
    assert r.ok and r.content["task"]["due"] is None


async def test_owner_items_refused_for_inhabitants_but_owner_can(env):
    org, caps, ledger, db, _ = env
    m = mission()
    own = owner_task(org, "Renew swim membership")
    r = await caps["task_update"].execute(NotApproved(**ctx(m, key="x").__dict__), {"task_id": own["id"], "status": "done"})
    assert not r.ok and r.receipt.status == "denied" and r.receipt.detail == {"rule": "tasks.owner_task", "needs_owner": True}
    assert org._task(org._row(own["id"]))["status"] == "open"
    r = await caps["task_update"].execute(ctx(m, key="y"), {"task_id": "tsk_none", "priority": 1})
    assert not r.ok and r.receipt.detail["rule"] == "tasks.unknown_task"
    out = org.owner_act("complete", {"task_id": own["id"]})
    assert out["task"]["status"] == "done" and ledger.world()[-1]["actor"] == "owner"
    other = owner_task(org, "Something")
    out = org.owner_act("update", {"task_id": other["id"], "status": "dropped", "title": "Something else"})
    assert out["task"]["status"] == "dropped" and out["task"]["title"] == "Something else"
    assert count(db) == 2  # nothing deleted


def test_owner_actions_validate(env):
    org, *_ = env
    acts = org.owner_actions()
    assert set(acts) == {"add", "update", "complete"}
    for bad in [("drop", {}), ("add", {}), ("add", {"title": "x", "due": "tomorrow"}),
                ("update", {"task_id": "tsk_none", "priority": 1}), ("complete", {"task_id": "tsk_none"}),
                ("update", {"task_id": "t", "status": "archived"})]:
        with pytest.raises(ValueError):
            org.owner_act(*bad)


async def test_list(env):
    org, caps, *_ = env
    a = owner_task(org, "A", due=d(5), priority=2)
    b = owner_task(org, "B", due=d(1), priority=3)
    c = owner_task(org, "C", priority=1)
    e = owner_task(org, "E", due=d(1), priority=1)
    org.owner_act("complete", {"task_id": a["id"]})
    r = await caps["task_list"].execute(ctx(mission()), {})
    assert [t["title"] for t in r.content["tasks"]] == ["E", "B", "C"] and r.content["note"] == "Habitat-native task list."
    r = await caps["task_list"].execute(ctx(mission()), {"status": "all", "due_before": d(3)})
    assert [t["title"] for t in r.content["tasks"]] == ["E", "B"]
    r = await caps["task_list"].execute(ctx(mission()), {"status": "done"})
    assert [t["title"] for t in r.content["tasks"]] == ["A"]
    assert caps["task_list"].rule(mission(), {"status": "later"}).rule == "tasks.invalid"
    assert caps["task_list"].rule(mission(), {"due_before": "x"}).rule == "tasks.invalid"
    del c, e, b


def test_state_shape(env):
    org, caps, ledger, db, clock = env
    keys = {"id", "title", "notes", "due", "status", "priority", "created_by", "created_at", "updated_at", "completed_at"}
    owner_task(org, "late", priority=3)
    owner_task(org, "soon", due=d(1))
    dropped = owner_task(org, "dropped")
    org.owner_act("update", {"task_id": dropped["id"], "status": "dropped"})
    for i in range(12):
        t = owner_task(org, f"done{i}")
        clock.t = NOW + timedelta(minutes=i)
        org.owner_act("complete", {"task_id": t["id"]})
    s = org.state()
    assert set(s) == {"tasks"} and all(set(t) == keys for t in s["tasks"])
    titles = [t["title"] for t in s["tasks"]]
    assert titles[:2] == ["soon", "late"]
    assert titles[2:] == [f"done{i}" for i in range(11, 1, -1)]
    assert "dropped" not in titles


async def test_rules_do_not_mutate(env):
    org, caps, ledger, db, _ = env
    org.seed()
    snap = ([tuple(r) for r in db.query("SELECT * FROM tasks_items ORDER BY id")], len(ledger.events))
    tid = org.state()["tasks"][0]["id"]
    m = mission()
    caps["task_add"].rule(m, {"title": "x"})
    caps["task_update"].rule(m, {"task_id": tid, "status": "done"})
    caps["task_update"].rule(m, {"task_id": tid, "priority": 1})
    caps["task_list"].rule(m, {})
    assert ([tuple(r) for r in db.query("SELECT * FROM tasks_items ORDER BY id")], len(ledger.events)) == snap


def test_seed_idempotent_and_relative(env):
    org, caps, ledger, db, _ = env
    org.seed()
    n = count(db)
    org.seed()
    assert count(db) == n and n >= 10
    rows = {r["title"]: dict(r) for r in db.query("SELECT * FROM tasks_items")}
    assert all(r["created_by"] == "owner" for r in rows.values())
    sheet = rows["Send Tomasz the second-annotator spreadsheet"]
    assert sheet["due"] == d(2) and sheet["priority"] == 1
    assert rows["Book the restaurant for Dad's 70th"]["due"] == d(5)
    assert rows["Reply to reviewer 2"]["due"] == d(6)
    assert rows["Renew swim membership"]["due"] == d(-3)
    assert rows["Back up the notebook scans"]["due"] is None
    assert sum(1 for r in rows.values() if r["status"] == "done") == 2
    assert all(r["completed_at"] for r in rows.values() if r["status"] == "done")
    db2 = Database()
    org2 = create_tasks(db2, FakeLedger(), now=Clock(NOW + timedelta(days=30)))
    org2.seed()
    due = db2.one("SELECT due FROM tasks_items WHERE title = 'Reply to reviewer 2'")["due"]
    assert date.fromisoformat(due) == TODAY + timedelta(days=36)
