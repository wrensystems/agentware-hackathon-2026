"""Owner proactivity preferences, enforced in Habitat.detect; kill switch states in Habitat.state().

Clocks are injected as LOCAL wall-clock times made aware with ``.astimezone()``, so the tests mean the same
thing on a UTC CI machine as here.
"""
from __future__ import annotations

import asyncio
import dataclasses
from datetime import datetime

import pytest

from habitat.app import build_habitat
from habitat.contracts import K
from habitat.contracts.missions import TriggerHit
from habitat.preferences import SettingsError, in_window, validate

from tests.support.harness import offline_settings


def local(y, mo, d, h, mi=0):
    return datetime(y, mo, d, h, mi).astimezone()


@pytest.fixture
def hab(tmp_path):
    h = build_habitat(offline_settings(tmp_path), mode="offline-demo")
    for r in h.responsibilities:                    # only the test's own detector speaks
        h.set_enabled(r.name, False)
    hits: list[TriggerHit] = []
    base = h.responsibilities[0]
    probe = dataclasses.replace(base, name="probe", detect=lambda ctx: list(hits))
    h.missions.register(probe)
    h.responsibilities.append(probe)
    h.hits = hits
    yield h
    h.db.close()


def notes(h, reason):
    return [e for e in h.ledger.read(kinds=[K.NOTE]) if e.data.get("proactivity_suppressed") == reason]


def test_defaults_and_view(hab):
    v = hab.proactivity.view(local(2026, 11, 30, 12))["proactivity"]
    assert v["enabled"] is True and v["quiet_hours"] == {"start": "22:00", "end": "07:00"}
    assert v["max_unprompted_per_day"] == 3 and v["snooze_until"] is None
    assert v["today"] == {"unprompted": 0, "remaining": 3, "quiet_now": False, "blocked_by": None}
    assert hab.proactivity.view(local(2026, 11, 30, 23))["proactivity"]["today"]["quiet_now"] is True


@pytest.mark.parametrize("patch", [
    {"enabled": "yes"}, {"quiet_hours": {"start": "25:00"}}, {"quiet_hours": {"start": "7:00"}},
    {"max_unprompted_per_day": 25}, {"max_unprompted_per_day": -1}, {"max_unprompted_per_day": True},
    {"snooze_until": "tomorrow"}, {"snooze_until": 5}, {"colour": "blue"}])
def test_validation_rejects(patch):
    with pytest.raises(SettingsError):
        validate(patch)


def test_update_records_owner_note(hab):
    out = hab.proactivity.update({"max_unprompted_per_day": 5, "quiet_hours": {"end": "06:30"}})
    p = out["proactivity"]
    assert p["max_unprompted_per_day"] == 5 and p["quiet_hours"] == {"start": "22:00", "end": "06:30"}
    note = [e for e in hab.ledger.read(kinds=[K.NOTE]) if "preferences" in e.data][-1]
    assert note.actor == "owner" and set(note.data["preferences"]) == {"max_unprompted_per_day", "quiet_hours"}


def test_quiet_window_wraps_midnight():
    from datetime import time
    s, e = time(22), time(7)
    assert in_window(time(23, 30), s, e) and in_window(time(0, 10), s, e) and in_window(time(6, 59), s, e)
    assert not in_window(time(7), s, e) and not in_window(time(12), s, e)
    assert in_window(time(13), time(12), time(14)) and not in_window(time(15), time(12), time(14))
    assert not in_window(time(3), time(5), time(5))


def test_quiet_hours_hold_back_then_fire_later_and_note_once(hab):
    hab.hits.append(TriggerHit("probe:1", "do the thing"))
    assert hab.detect(now=local(2026, 11, 30, 23)) == []
    assert hab.detect(now=local(2026, 11, 30, 23, 30)) == []
    assert len(notes(hab, "quiet_hours")) == 1                       # one per reason per day, not per poll
    assert not hab.ledger.read(kinds=[K.TRIGGER_FIRED])
    created = hab.detect(now=local(2026, 12, 1, 8))                    # the restriction lifted; still due
    assert len(created) == 1 and created[0].context["trigger_key"] == "probe:1"


def test_daily_limit_by_local_day(hab):
    hab.proactivity.update({"max_unprompted_per_day": 2})
    hab.hits.extend(TriggerHit(f"probe:{i}", "x") for i in range(3))
    assert len(hab.detect(now=local(2026, 11, 30, 10))) == 2
    assert len(notes(hab, "daily_limit")) == 1
    assert hab.proactivity.view(local(2026, 11, 30, 11))["proactivity"]["today"]["remaining"] == 0
    assert len(hab.detect(now=local(2026, 12, 1, 10))) == 1            # a new local day
    assert hab.proactivity.view(local(2026, 12, 1, 11))["proactivity"]["today"]["unprompted"] == 1


def test_disabled_and_snooze(hab):
    hab.hits.append(TriggerHit("probe:1", "x"))
    hab.proactivity.update({"enabled": False})
    assert hab.detect(now=local(2026, 11, 30, 10)) == [] and len(notes(hab, "disabled")) == 1
    hab.proactivity.update({"enabled": True, "snooze_until": local(2026, 11, 30, 15).isoformat()})
    assert hab.detect(now=local(2026, 11, 30, 12)) == [] and len(notes(hab, "snoozed")) == 1
    assert len(hab.detect(now=local(2026, 11, 30, 16))) == 1


def test_run_now_bypasses_preferences_but_not_a_disabled_responsibility(hab):
    hab.hits.append(TriggerHit("probe:1", "x"))
    hab.proactivity.update({"enabled": False, "max_unprompted_per_day": 0})
    hab.set_enabled("probe", False)
    assert hab.detect(only="probe", now=local(2026, 11, 30, 23)) == []
    hab.set_enabled("probe", True)
    assert len(hab.detect(only="probe", now=local(2026, 11, 30, 23))) == 1
    assert hab.proactivity.view(local(2026, 11, 30, 23))["proactivity"]["today"]["unprompted"] == 0


async def test_kill_states(hab):
    k = hab.state()["kill"]
    assert k["engaged"] is False and k["state"] == "running" and k["last"] is None
    mission = hab.missions.create("probe", objective="x")
    session, token = hab.sessions.issue(mission_id=mission.id, runtime="scripted", model="m")
    hab.missions.claim(mission.id, session.id)

    seen = []

    async def hook():
        seen.append(hab.state()["kill"]["state"])         # observed mid-trigger, no sleeps
        return [4242]

    hab.kill.on_terminate(hook)
    await hab.kill.trigger(reason="test stop")
    assert seen == ["stopping"]
    k = hab.state()["kill"]
    assert k["state"] == "stopped" and k["engaged"] and k["reason"] == "test stop" and k["since"]
    assert k["last"]["counts"]["sessions_revoked"] == 1 and k["last"]["counts"]["processes_terminated"] == 1
    assert k["last"]["counts"]["calls_cancelled"] == 0
    with pytest.raises(Exception):
        await hab.invoke(token, "orient", {})

    hab.kill.reset()
    k = hab.state()["kill"]
    assert k["state"] == "running" and not k["engaged"] and k["reason"] is None
    assert k["last"]["counts"]["sessions_revoked"] == 1
    hab.hits.append(TriggerHit("probe:after", "x"))
    assert len(hab.detect(now=local(2026, 11, 30, 12))) == 1


async def _asgi(app, method, path, body=b""):
    import json as _json
    sent = []
    messages = [{"type": "http.request", "body": body, "more_body": False}]

    async def receive():
        return messages.pop(0) if messages else {"type": "http.disconnect"}

    async def send(msg):
        sent.append(msg)

    scope = {"type": "http", "method": method, "path": path, "raw_path": path.encode(), "query_string": b"",
             "headers": [(b"content-type", b"application/json")], "http_version": "1.1", "scheme": "http",
             "server": ("test", 80), "client": ("test", 1), "root_path": ""}
    await app(scope, receive, send)
    status = next(m["status"] for m in sent if m["type"] == "http.response.start")
    data = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return status, _json.loads(data)


async def test_settings_routes(hab):
    from starlette.applications import Starlette

    from habitat.preferences import create_routes
    app = Starlette(routes=create_routes(hab))
    status, out = await _asgi(app, "GET", "/api/settings")
    assert status == 200 and set(out["proactivity"]["today"]) >= {"unprompted", "remaining", "quiet_now"}
    status, out = await _asgi(app, "POST", "/api/settings/proactivity", b'{"enabled": false, "snooze_until": null}')
    assert status == 200 and out["proactivity"]["enabled"] is False
    status, out = await _asgi(app, "POST", "/api/settings/proactivity", b'{"quiet_hours": {"start": "9pm"}}')
    assert status == 400 and "HH:MM" in out["error"]
