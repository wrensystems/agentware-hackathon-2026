"""Final independent security review of the integration branch. Each test reproduces a finding and stays as its
regression test (or is marked xfail(strict=True) while the finding is open)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from habitat.contracts import CapabilityContext
from habitat.contracts.governance import Session
from habitat.contracts.missions import Grant, Mission
from habitat.organs.home import create_home
from habitat.store import Database

QUIET = datetime(2026, 3, 10, 23, 0, tzinfo=timezone.utc)


class _Ledger:
    def append(self, *a, **k):
        return None


def _home(at):
    return create_home(Database(), _Ledger(), now=lambda: at, tz=timezone.utc)


def _mission(limits):
    return Mission(id="m1", responsibility="r", objective="o",
                   grant=Grant(capabilities=["home_state", "home_set"], limits={"home": limits}))


def _ctx(m, *, owner_approved=False):
    return CapabilityContext(session=Session(id="s1", mission_id=m.id, runtime="t", model="x"), mission=m,
                             call_id="c", idempotency_key="k", owner_approved=owner_approved)


# --- Finding: an approvable (needs_owner) objection masked the mission's hard change limit -----------------------
# home_set evaluated quiet hours / thermostat range BEFORE the per-mission change limit, so a mission that had
# used up its budget got a needs_owner refusal instead of the hard one. The kernel's exercise-time recheck binds the
# approval to that needs_owner rule, and the organ's execute accepts any needs_owner refusal when owner_approved,
# so an approved request went through despite the hard limit ("any other objection blocks it" was not true).
def test_home_rate_limit_is_not_masked_by_quiet_hours_and_survives_owner_approval():
    organ = _home(QUIET)
    home_set = next(c for c in organ.capabilities() if c.name == "home_set")
    m = _mission({"max_changes": 1})
    assert asyncio.run(home_set.execute(_ctx(m), {"device": "study_lamp", "setting": "brightness", "value": 10})).ok
    loud = {"device": "study_speaker", "setting": "volume", "value": 80}
    decision = home_set.rule(m, loud)
    assert decision.rule == "home.rate_limit" and decision.needs_owner is False
    assert asyncio.run(home_set.execute(_ctx(m, owner_approved=True), loud)).ok is False


def test_home_rate_limit_is_not_masked_by_thermostat_range():
    organ = _home(QUIET)
    home_set = next(c for c in organ.capabilities() if c.name == "home_set")
    m = _mission({"max_changes": 1})
    assert asyncio.run(home_set.execute(_ctx(m), {"device": "study_lamp", "setting": "brightness", "value": 10})).ok
    hot = {"device": "thermostat", "setting": "target_c", "value": 29}
    decision = home_set.rule(m, hot)
    assert decision is not None and decision.rule == "home.rate_limit"
