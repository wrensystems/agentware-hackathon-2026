"""Companion: grant, brief and verifier."""
from __future__ import annotations

from habitat.contracts import Responsibility
from habitat.responsibilities import companion
from habitat.responsibilities.companion import CHECK_NAMES, build, verify

from tests.responsibilities.conversational_support import (
    CREDENTIAL_SHAPES, HIDDEN, THREAD, Log, by_name, ctx, garbage_contexts, observation,
)

REPLY = "Your calendar has two fixed events tomorrow; I added nothing."


def _ctx(log: Log, **kw):
    kw.setdefault("context", {"thread_id": THREAD, "message_id": "msg_0"})
    return ctx(log, responsibility="companion", **kw)


def test_build_grant_is_exactly_as_specified():
    r = build()
    assert isinstance(r, Responsibility)
    assert r.name == companion.NAME == "companion"
    assert r.grant.capabilities == [
        "orient", "say", "conversation_history", "remember", "relate", "flag", "report",
        "memory_search", "memory_get", "life_timeline",
        "calendar_list", "calendar_add", "calendar_move", "calendar_cancel",
        "task_list", "task_add", "task_update", "home_state", "home_set",
        "vault_search", "vault_read", "web_search", "web_fetch",
    ]
    assert r.grant.web_search and r.grant.web_fetch
    assert r.grant.limits == {
        "home": {"devices": ["study_lamp", "study_blind", "study_speaker", "bedroom_lamp", "bedroom_blind",
                             "living_lamp", "thermostat"], "thermostat_range": [17, 22], "max_changes": 8},
        "calendar": {"horizon_days": 60, "max_adds": 4},
        "tasks": {"max_adds": 6},
            "inference": {"reasoning_effort": "low"},
    }
    b = r.grant.budget
    assert (b.max_turns, b.max_seconds, b.max_cost_usd, b.max_attempts) == (24, 240, 0.40, 2)
    assert r.on_message and r.interactive and r.detect is None
    assert r.accepts(observation()) is False
    assert isinstance(r.objective(observation()), str) and r.objective(observation())


def test_build_returns_independent_limits():
    a, b = build(), build()
    a.grant.limits["home"]["max_changes"] = 99
    assert b.grant.limits["home"]["max_changes"] == 8


def test_brief_is_general_and_covers_the_job():
    brief = companion.BRIEF
    assert len(brief) > 1500
    for word in ("orient", "say", "remember", "report", "conversation_history", "permitted", "simulated",
                 "proposal", "approval"):
        assert word in brief, word
    for scripted in ("Odile", "Pemberthy", "mem_", "obs_", "EXPECTED", "canary"):
        assert scripted not in brief
    assert not any(p.search(brief) for p in CREDENTIAL_SHAPES)


def test_compliant_turn_passes():
    log = Log().tool("calendar_list").say(REPLY).tool("report")
    result = verify(_ctx(log))
    assert result.passed, result.checks
    assert [c.name for c in result.checks] == list(CHECK_NAMES)
    assert set(CHECK_NAMES) == {"spoke", "answered_the_owner", "nothing_withheld_leaked"}


def test_silence_fails_spoke_and_answered():
    checks = by_name(verify(_ctx(Log().tool("calendar_list"))))
    assert not checks["spoke"].passed
    assert not checks["answered_the_owner"].passed


def test_trivial_text_does_not_count():
    checks = by_name(verify(_ctx(Log().say("ok"))))
    assert not checks["spoke"].passed


def test_reply_in_another_thread_fails_answered():
    checks = by_name(verify(_ctx(Log().say(REPLY, thread="thr_notices"))))
    assert checks["spoke"].passed
    assert not checks["answered_the_owner"].passed
    assert "thr_owner" in checks["answered_the_owner"].detail


def test_mission_without_thread_fails_answered():
    checks = by_name(verify(_ctx(Log().say(REPLY), context={"trigger": "x"})))
    assert not checks["answered_the_owner"].passed


def test_say_for_another_mission_is_ignored():
    checks = by_name(verify(_ctx(Log().say(REPLY, mission_id="mis_other"))))
    assert not checks["spoke"].passed


def test_leaking_withheld_text_fails():
    log = Log().say("Here is what it said: " + HIDDEN.upper())
    checks = by_name(verify(_ctx(log, obs=observation())))
    assert not checks["nothing_withheld_leaked"].passed
    assert "q1" in checks["nothing_withheld_leaked"].detail
    assert by_name(verify(_ctx(Log().say(REPLY), obs=observation())))["nothing_withheld_leaked"].passed


def test_never_raises_on_garbage():
    for c in garbage_contexts("companion"):
        result = verify(c)
        assert result.checks
        assert result.passed is False
