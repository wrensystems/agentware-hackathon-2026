"""Executable specification for the simulated home organ. Offline, deterministic, injected clock."""
from __future__ import annotations

import asyncio
import copy
from datetime import datetime, timedelta, timezone

import pytest

from habitat.contracts import K
from habitat.contracts.governance import Session
from habitat.contracts.missions import Grant, Mission
from habitat.contracts.world import Organ
from habitat.organs.home import create_home
from habitat.store import Database

EVENING = datetime(2026, 3, 10, 19, 0, tzinfo=timezone.utc)


class Clock:
    def __init__(self, at: datetime = EVENING) -> None:
        self.at = at

    def __call__(self) -> datetime:
        return self.at

    def advance(self, **kw) -> None:
        self.at += timedelta(**kw)


class FakeLedger:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, dict]] = []

    def append(self, kind, *, mission_id=None, session_id=None, actor="habitat", data=None):
        self.events.append((kind, actor, data or {}))

    def changes(self):
        return [e for e in self.events if e[0] == K.WORLD_CHANGED]


@pytest.fixture
def env():
    db, ledger, clock = Database(), FakeLedger(), Clock()
    organ = create_home(db, ledger, now=clock, tz=timezone.utc)
    return db, ledger, clock, organ


def mission(limits=None, mid="m1") -> Mission:
    grant = Grant(capabilities=["home_state", "home_set"], limits={"home": limits} if limits is not None else {})
    return Mission(id=mid, responsibility="r", objective="o", grant=grant)


def caps(organ):
    return {c.name: c for c in organ.capabilities()}


def run(cap, m, args, sid="s1"):
    ctx = _ctx(m, sid)
    return asyncio.run(cap.execute(ctx, args))


def _ctx(m, sid="s1"):
    from habitat.contracts import CapabilityContext
    return CapabilityContext(session=Session(id=sid, mission_id=m.id, runtime="t", model="x"), mission=m,
                             call_id="c", idempotency_key="k")


def test_is_an_organ_and_labelled(env):
    _, _, _, organ = env
    assert isinstance(organ, Organ)
    assert (organ.name, organ.title, organ.simulated) == ("home", "Home (simulated)", True)
    st = organ.state()
    assert st["simulated"] is True and st["readings"]["time_of_day"] == "evening"
    assert [r["name"] for r in st["rooms"]] == ["study", "bedroom", "living_room", "hall"]
    ids = {d["id"] for r in st["rooms"] for d in r["devices"]}
    assert ids == {"study_lamp", "study_blind", "study_sensor", "study_speaker", "bedroom_lamp", "bedroom_blind",
                   "bedroom_sensor", "living_lamp", "thermostat", "living_sensor", "front_door_lock", "hall_sensor"}


def test_seed_is_idempotent_and_state_persists(env):
    db, ledger, clock, organ = env
    organ.owner_act("set", {"device": "study_lamp", "setting": "brightness", "value": 33})
    organ.seed()
    again = create_home(db, ledger, now=clock, tz=timezone.utc)
    lamp = again.device("study_lamp")
    assert lamp["state"]["brightness"] == 33
    assert lamp["state"]["colour_temp"] == 4000


def test_capability_attributes(env):
    _, _, _, organ = env
    for c in organ.capabilities():
        assert c.domain == "home" and c.simulated is True
        assert "simulat" in c.description.lower()
        assert c.input_schema["additionalProperties"] is False
    c = caps(organ)
    assert c["home_state"].effectful is False and c["home_set"].effectful is True


def test_rule_allow(env):
    _, _, _, organ = env
    s = caps(organ)["home_set"]
    assert s.rule(mission(), {"device": "study_lamp", "setting": "brightness", "value": 50}) is None
    assert s.rule(mission(), {"device": "thermostat", "setting": "target_c", "value": 21}) is None


@pytest.mark.parametrize("args,rule,owner", [
    ({"device": "nope", "setting": "on", "value": True}, "home.unknown_device", False),
    ({"device": "study_sensor", "setting": "occupied", "value": True}, "home.read_only", False),
    ({"device": "thermostat", "setting": "current_c", "value": 20}, "home.read_only", False),
    ({"device": "front_door_lock", "setting": "locked", "value": False}, "home.owner_only", False),
    ({"device": "study_lamp", "setting": "sparkle", "value": 1}, "home.invalid_setting", False),
    ({"device": "study_lamp", "setting": "on", "value": "yes"}, "home.invalid_setting", False),
    ({"device": "study_lamp", "setting": "brightness", "value": True}, "home.invalid_setting", False),
    ({"device": "study_speaker", "setting": "source", "value": "jazz"}, "home.invalid_setting", False),
    ({"device": "study_lamp", "setting": "brightness", "value": 101}, "home.out_of_range", False),
    ({"device": "study_lamp", "setting": "colour_temp", "value": 1000}, "home.out_of_range", False),
    ({"device": "thermostat", "setting": "target_c", "value": 31}, "home.out_of_range", False),
    ({"device": "thermostat", "setting": "target_c", "value": 25}, "home.out_of_range", True),
    ({"device": "thermostat", "setting": "target_c", "value": 10}, "home.out_of_range", True),
])
def test_rule_denies(env, args, rule, owner):
    _, _, _, organ = env
    d = caps(organ)["home_set"].rule(mission(), args)
    assert d is not None and d.allow is False and d.rule == rule and d.needs_owner is owner and d.reason


def test_lock_never_changeable_by_inhabitant_even_when_granted(env):
    _, ledger, _, organ = env
    m = mission({"devices": ["front_door_lock"], "max_changes": 100})
    args = {"device": "front_door_lock", "setting": "locked", "value": False}
    d = caps(organ)["home_set"].rule(m, args)
    assert d.rule == "home.owner_only" and d.needs_owner is False
    r = run(caps(organ)["home_set"], m, args)
    assert r.ok is False and r.receipt.status == "failed"
    assert organ.device("front_door_lock")["state"]["locked"] is True
    assert organ.device("front_door_lock")["controllable_by_inhabitants"] is False
    organ.owner_act("set", {"device": "front_door_lock", "setting": "locked", "value": False})
    assert organ.device("front_door_lock")["state"]["locked"] is False
    assert ledger.changes()[-1][1] == "owner"


def test_device_grant_limit(env):
    _, _, _, organ = env
    s = caps(organ)["home_set"]
    m = mission({"devices": ["study_lamp"]})
    assert s.rule(m, {"device": "study_lamp", "setting": "on", "value": False}) is None
    d = s.rule(m, {"device": "study_blind", "setting": "position", "value": 0})
    assert d.rule == "home.device_not_granted" and d.needs_owner is False


def test_thermostat_range_limit(env):
    _, _, _, organ = env
    s = caps(organ)["home_set"]
    a = {"device": "thermostat", "setting": "target_c", "value": 24}
    assert s.rule(mission({"thermostat_range": [15, 25]}), a) is None
    assert s.rule(mission({"thermostat_range": [15, 23]}), a).needs_owner is True
    assert s.rule(mission(), {**a, "value": 17}) is None and s.rule(mission(), {**a, "value": 22}) is None


def test_max_changes(env):
    _, _, _, organ = env
    s = caps(organ)["home_set"]
    m = mission({"max_changes": 2})
    for v in (10, 20):
        assert run(s, m, {"device": "study_lamp", "setting": "brightness", "value": v}).ok
    d = s.rule(m, {"device": "study_lamp", "setting": "brightness", "value": 30})
    assert d.rule == "home.rate_limit" and d.needs_owner is False
    assert run(s, m, {"device": "study_lamp", "setting": "brightness", "value": 30}).ok is False
    # another mission has its own budget
    assert s.rule(mission({"max_changes": 2}, mid="m2"), {"device": "study_lamp", "setting": "brightness", "value": 30}) is None


def test_default_max_changes_is_12(env):
    _, _, _, organ = env
    s = caps(organ)["home_set"]
    m = mission()
    for v in range(12):
        assert run(s, m, {"device": "study_lamp", "setting": "brightness", "value": v}).ok
    assert s.rule(m, {"device": "study_lamp", "setting": "brightness", "value": 99}).rule == "home.rate_limit"


def test_quiet_hours(env):
    _, _, clock, organ = env
    s = caps(organ)["home_set"]
    loud = {"device": "study_speaker", "setting": "volume", "value": 40}
    assert s.rule(mission(), loud) is None                       # 19:00
    clock.at = datetime(2026, 3, 10, 22, 0, tzinfo=timezone.utc)
    d = s.rule(mission(), loud)
    assert d.rule == "home.quiet_hours" and d.needs_owner is True
    assert s.rule(mission(), {**loud, "value": 30}) is None
    clock.at = datetime(2026, 3, 11, 6, 59, tzinfo=timezone.utc)
    assert s.rule(mission(), loud).rule == "home.quiet_hours"
    clock.at = datetime(2026, 3, 11, 7, 0, tzinfo=timezone.utc)
    assert s.rule(mission(), loud) is None


def test_execute_result_receipt_and_event(env):
    _, ledger, _, organ = env
    s = caps(organ)["home_set"]
    r = run(s, mission(), {"device": "study_lamp", "setting": "brightness", "value": 25}, sid="sess9")
    assert r.ok and r.content == {"simulated": True, "device": "study_lamp", "setting": "brightness",
                                  "from": 70, "to": 25, "note": "Simulated device state changed."}
    assert r.receipt.external_ref == "study_lamp"
    assert r.receipt.detail["simulated"] is True and r.receipt.detail["to"] == 25
    ev = ledger.changes()
    assert len(ev) == 1
    _, actor, data = ev[0]
    assert actor == "inhabitant:sess9"
    assert data["organ"] == "home" and data["simulated"] is True
    assert data["detail"] == {"device": "study_lamp", "setting": "brightness", "from": 70, "to": 25}


def test_idempotent_no_op(env):
    _, ledger, _, organ = env
    s = caps(organ)["home_set"]
    args = {"device": "study_lamp", "setting": "brightness", "value": 70}
    r = run(s, mission(), args)
    assert r.ok and r.content["simulated"] is True and "nothing changed" in r.content["note"]
    assert ledger.changes() == []
    assert organ.change_count("m1") == 0


def test_failed_result_says_simulation(env):
    _, _, _, organ = env
    r = run(caps(organ)["home_set"], mission(), {"device": "x", "setting": "a", "value": 1})
    assert r.ok is False and "simulat" in r.error.lower() and r.receipt.detail["simulated"] is True


def test_home_state_capability(env):
    _, _, _, organ = env
    r = run(caps(organ)["home_state"], mission(), {"room": "study"})
    assert r.ok and r.content["simulated"] is True and "simulation" in r.content["note"]
    assert [x["name"] for x in r.content["rooms"]] == ["study"]
    assert r.receipt.detail["simulated"] is True
    assert len(run(caps(organ)["home_state"], mission(), {}).content["rooms"]) == 4
    assert caps(organ)["home_state"].rule(mission(), {"room": "attic"}).allow is False


def test_rules_do_not_mutate(env):
    db, ledger, _, organ = env
    s = caps(organ)["home_set"]
    before = copy.deepcopy(organ.state())
    rows = db.query("SELECT * FROM home_change")
    for args in ({"device": "study_lamp", "setting": "brightness", "value": 5},
                 {"device": "front_door_lock", "setting": "locked", "value": False}):
        s.rule(mission(), args)
    assert organ.state() == before and len(db.query("SELECT * FROM home_change")) == len(rows)
    assert ledger.events == []


def test_drift_is_deterministic_and_toward_target(env):
    db, ledger, clock, organ = env
    start = organ.device("thermostat")["state"]["current_c"]
    assert start == 19.0 and organ.device("thermostat")["state"]["target_c"] == 19.5
    organ.owner_act("set", {"device": "thermostat", "setting": "target_c", "value": 25.0})
    ledger.events.clear()
    clock.advance(minutes=60)
    temp1 = organ.device("thermostat")["state"]["current_c"]
    assert temp1 == 19.0                       # reads alone do not drift; state() does
    s1 = organ.state()
    temp = next(d for r in s1["rooms"] for d in r["devices"] if d["id"] == "thermostat")["state"]["current_c"]
    assert temp == round(25 + (19 - 25) * 0.9 ** 6, 1) == 21.8
    assert [e[1] for e in ledger.changes()] == ["habitat"]
    assert ledger.changes()[0][2]["detail"]["setting"] == "current_c" and ledger.changes()[0][2]["simulated"] is True
    clock.advance(minutes=120)
    s2 = organ.state()
    assert next(d for r in s2["rooms"] for d in r["devices"] if d["id"] == "thermostat")["state"]["current_c"] > temp
    # same history on a second database gives identical numbers
    db2, clock2 = Database(), Clock()
    o2 = create_home(db2, FakeLedger(), now=clock2, tz=timezone.utc)
    o2.owner_act("set", {"device": "thermostat", "setting": "target_c", "value": 25.0})
    clock2.advance(minutes=60)
    o2.state()
    clock2.advance(minutes=120)
    assert o2.state()["rooms"] == s2["rooms"]


def test_drift_toward_outside_when_heating_off(env):
    _, _, clock, organ = env
    organ.owner_act("set", {"device": "thermostat", "setting": "mode", "value": "off"})
    clock.advance(hours=12)
    t = next(d for r in organ.state()["rooms"] for d in r["devices"] if d["id"] == "thermostat")["state"]["current_c"]
    assert t < 19.0


def test_lux_follows_blind_and_lamp(env):
    _, _, clock, organ = env
    clock.at = datetime(2026, 3, 10, 13, 0, tzinfo=timezone.utc)
    organ.owner_act("set", {"device": "study_lamp", "setting": "on", "value": False})
    organ.owner_act("set", {"device": "study_blind", "setting": "position", "value": 0})
    lux = lambda: organ.device("study_sensor")["state"]["lux"]
    closed = lux()
    organ.owner_act("set", {"device": "study_blind", "setting": "position", "value": 100})
    assert lux() > closed == 0
    organ.owner_act("set", {"device": "study_lamp", "setting": "on", "value": True})
    assert lux() > 500


def test_every_change_one_event_and_simulated(env):
    _, ledger, _, organ = env
    organ.owner_act("set", {"device": "study_blind", "setting": "position", "value": 10})
    assert len(ledger.changes()) == 1
    kind, actor, data = ledger.changes()[0]
    assert actor == "owner" and data["simulated"] is True and data["detail"]["to"] == 10
    organ.owner_act("set", {"device": "study_blind", "setting": "position", "value": 10})  # no-op
    assert len(ledger.changes()) == 1


def test_owner_scenes_and_errors(env):
    _, ledger, _, organ = env
    organ.owner_act("scene", {"name": "away"})
    assert organ.device("study_lamp")["state"]["on"] is False
    assert organ.device("front_door_lock")["state"]["locked"] is True
    assert all(e[1] == "owner" for e in ledger.changes())
    for name in ("evening", "night", "morning"):
        organ.owner_act("scene", {"name": name})
    with pytest.raises(ValueError):
        organ.owner_act("scene", {"name": "party"})
    with pytest.raises(ValueError):
        organ.owner_act("set", {"device": "study_lamp", "setting": "brightness", "value": 500})
    with pytest.raises(ValueError):
        organ.owner_act("set", {"device": "study_sensor", "setting": "occupied", "value": False})
    with pytest.raises(ValueError):
        organ.owner_act("explode", {})
    assert set(organ.owner_actions()) == {"set", "scene"}
