from datetime import timedelta

import pytest

from habitat.contracts import Capability, Grant, MemoryRecord, Mission
from habitat.contracts.capabilities import CapabilityContext
from habitat.contracts.governance import Session

from .conftest import NOW, daily_csv


def mission(limits=None):
    return Mission(id="mis_1", responsibility="companion", objective="o",
                   grant=Grant(capabilities=["memory_search", "memory_get", "life_timeline"], limits=limits or {}))


def ctx(m):
    return CapabilityContext(session=Session(id="ses_1", mission_id=m.id, runtime="scripted", model="none"),
                             mission=m, call_id="call_1", idempotency_key="k")


def caps(env):
    return {c.name: c for c in env.life.capabilities()}


def add(env, id, domain, kind="self_report", status="active", statement="s", day=-1):
    env.memory.add(MemoryRecord(id=id, kind=kind, domain=domain, subject=f"{domain}:{id}", statement=statement,
                                source="owner", status=status, occurred_at=NOW + timedelta(days=day)))


def test_capabilities_shape(env):
    c = caps(env)
    assert set(c) == {"memory_search", "memory_get", "life_timeline"}
    for cap in c.values():
        assert isinstance(cap, Capability)
        assert cap.domain == "life" and cap.effectful is False and cap.simulated is False
        assert cap.input_schema["additionalProperties"] is False and callable(cap.rule)


async def test_search_active_only_by_default_and_proposed_marked(env):
    add(env, "a", "belief", statement="swim helps", day=-3)
    add(env, "b", "belief", statement="swim maybe", kind="interpretation", status="proposed", day=-1)
    add(env, "c", "belief", statement="swim never", status="retracted", day=-2)
    s = caps(env)["memory_search"]
    m = mission()
    res = await s.execute(ctx(m), {"query": "swim"})
    assert res.ok and [r["id"] for r in res.content["records"]] == ["a"]
    assert "hypothes" in res.content["note"]
    res = await s.execute(ctx(m), {"query": "swim", "include_proposed": True})
    got = {r["id"]: r["status"] for r in res.content["records"]}
    assert got == {"a": "active", "b": "proposed"}    # never the retracted one
    assert res.receipt is not None and res.receipt.status == "completed"


async def test_search_domain_confinement(env):
    add(env, "j", "journal", statement="notebooks")
    add(env, "s", "sleep", statement="notebooks", kind="observation")
    s = caps(env)["memory_search"]
    m = mission({"life": {"domains": ["journal"]}})
    denial = s.rule(m, {"domains": ["journal", "sleep"]})
    assert denial is not None and not denial.allow and denial.rule == "life.domain_not_granted"
    assert s.rule(m, {"domains": ["journal"]}) is None
    res = await s.execute(ctx(m), {"query": "notebooks"})
    assert [r["id"] for r in res.content["records"]] == ["j"]   # confined even when no domain is named
    res = await s.execute(ctx(m), {"domains": ["sleep"]})
    assert not res.ok and res.receipt.status == "failed"
    unconfined = await s.execute(ctx(mission()), {"query": "notebooks"})
    assert {r["id"] for r in unconfined.content["records"]} == {"j", "s"}


async def test_search_filters_and_limit(env):
    for d in range(1, 41):
        add(env, f"r{d}", "journal", statement="entry", day=-d)
    s = caps(env)["memory_search"]
    res = await s.execute(ctx(mission()), {"limit": 100})
    assert len(res.content["records"]) == 30
    assert res.content["records"][0]["id"] == "r1"   # newest first
    since = (NOW - timedelta(days=3)).date().isoformat()
    until = (NOW - timedelta(days=2)).date().isoformat()
    res = await s.execute(ctx(mission()), {"since": since, "until": until})
    assert [r["id"] for r in res.content["records"]] == ["r2", "r3"]
    bad = await s.execute(ctx(mission()), {"since": "yesterday-ish"})
    assert not bad.ok


async def test_memory_get(env):
    env.memory.add(MemoryRecord(id="h", kind="interpretation", domain="sleep", subject="hyp", statement="maybe",
                                source="inhabitant:ses_0", evidence_refs=["obs1"], tags=["t"], status="proposed"))
    add(env, "gone", "journal", status="retracted")
    g = caps(env)["memory_get"]
    res = await g.execute(ctx(mission()), {"record_id": "h"})
    assert res.ok and res.content["record"]["evidence_refs"] == ["obs1"] and res.content["record"]["tags"] == ["t"]
    assert res.content["record"]["status"] == "proposed"
    assert not (await g.execute(ctx(mission()), {"record_id": "gone"})).ok
    assert not (await g.execute(ctx(mission()), {"record_id": "missing"})).ok
    m = mission({"life": {"domains": ["journal"]}})
    assert g.rule(m, {"record_id": "h"}).rule == "life.domain_not_granted"


async def test_timeline_arithmetic_and_trend(env):
    values = [7.0, 7.0, 7.0, 7.0, 5.0, 5.0, 5.0]
    env.life.ingest("s.csv", daily_csv({"sleep_hours": values}))
    t = caps(env)["life_timeline"]
    res = await t.execute(ctx(mission()), {"domain": "sleep", "days": 14})
    out = res.content
    assert out["unit"] == "hours" and out["metric"] == "sleep_hours"
    assert [p["value"] for p in out["points"]] == values
    assert out["points"][-1]["date"] == NOW.date().isoformat()
    assert out["summary"] == {"n": 7, "mean": 6.14, "min": 5.0, "max": 7.0, "last_3_mean": 5.0, "trend": "falling"}
    assert "not a conclusion" in out["note"]
    res = await t.execute(ctx(mission()), {"domain": "sleep", "days": 3})
    assert res.content["summary"]["n"] == 3 and res.content["summary"]["trend"] == "insufficient_data"
    flat = [6.0] * 6
    env.life.ingest("h.csv", daily_csv({"hrv_ms": flat}))
    res = await t.execute(ctx(mission()), {"domain": "physiology", "metric": "hrv_ms"})
    assert res.content["summary"]["trend"] == "flat"
    assert t.rule(mission({"life": {"domains": ["journal"]}}), {"domain": "sleep"}).rule == "life.domain_not_granted"


@pytest.mark.parametrize("values,trend", [([5, 5, 5, 5, 6, 6, 6], "rising"), ([5, 5, 5, 5, 5, 5, 5], "flat")])
async def test_timeline_trends(env, values, trend):
    env.life.ingest("a.csv", daily_csv({"steps": [v * 1000 for v in values]}))
    res = await caps(env)["life_timeline"].execute(ctx(mission()), {"domain": "activity"})
    assert res.content["summary"]["trend"] == trend
