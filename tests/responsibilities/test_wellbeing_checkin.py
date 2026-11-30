"""Wellbeing Check-in: grant, brief, signal trigger and verifier."""
from __future__ import annotations

from datetime import datetime

from habitat.contracts import DetectContext, Responsibility
from habitat.responsibilities import wellbeing_checkin
from habitat.responsibilities.wellbeing_checkin import CHECK_NAMES, build, detect, verify

from tests.responsibilities.conversational_support import (
    CREDENTIAL_SHAPES, HIDDEN, Log, by_name, ctx, garbage_contexts, observation,
)

MESSAGE = "Your sleep averaged 5.4 hours over the last five nights, against 7.1 over the month before."


def signal(key: str = "sleep-short-3", **over):
    s = {"key": key, "kind": "sleep_short_run", "summary": "Three nights under six hours in the last five.",
         "evidence": ["rec_a", "rec_b", "rec_c"], "window_days": 5}
    s.update(over)
    return s


def _dctx(world) -> DetectContext:
    return DetectContext(now=datetime(2026, 11, 29, 9, 0), memory=None, world=world, events=lambda **kw: [])


def _ctx(log: Log, **kw):
    return ctx(log, responsibility="wellbeing_checkin", context={"trigger": "signal"}, **kw)


def test_build_grant_is_exactly_as_specified():
    r = build()
    assert isinstance(r, Responsibility)
    assert r.name == wellbeing_checkin.NAME == "wellbeing_checkin"
    assert r.grant.capabilities == ["orient", "say", "remember", "relate", "memory_search", "memory_get", "life_timeline",
                                    "calendar_list", "calendar_add", "task_list", "task_add", "home_state",
                                    "home_set", "checkpoint", "report"]
    assert not r.grant.web_search and not r.grant.web_fetch
    assert r.grant.limits == {
        "home": {"devices": ["study_lamp", "bedroom_lamp", "study_blind", "bedroom_blind"], "max_changes": 3},
        "calendar": {"horizon_days": 7, "max_adds": 1},
        "tasks": {"max_adds": 1},
    }
    b = r.grant.budget
    assert (b.max_turns, b.max_seconds, b.max_cost_usd, b.max_attempts) == (20, 240, 0.40, 2)
    assert r.detect is detect
    assert r.accepts(observation()) is False
    assert r.objective(observation())


def test_brief_is_general():
    brief = wellbeing_checkin.BRIEF
    assert len(brief) > 1500
    for word in ("orient", "mission.why", "life_timeline", "memory_search", "remember", "evidence_refs",
                 "flexible", "(simulated) study lamp", "diagnosis", "report"):
        assert word in brief, word
    for scripted in ("Odile", "Pemberthy", "mem_", "obs_", "EXPECTED", "canary"):
        assert scripted not in brief
    assert not any(p.search(brief) for p in CREDENTIAL_SHAPES)


def test_detect_one_hit_for_one_signal():
    hits = detect(_dctx({"life": {"signals": [signal()]}}))
    assert len(hits) == 1
    h = hits[0]
    assert h.dedupe_key == "wellbeing:2026-11-29"
    assert h.objective == ("Look into what the owner's own records show this week and check in with them: "
                           "Three nights under six hours in the last five.")
    assert h.context["trigger"] == "signal"
    assert h.context["signal"] == signal()
    assert h.context["signals"] == [signal()]
    assert h.context["query_text"] == "sleep_short_run Three nights under six hours in the last five."


def test_detect_three_signals_make_one_hit_carrying_all_three():
    world = {"life": {"signals": [signal("a", summary="A."), signal("b", summary="B."), signal("c", summary="C.")]}}
    hits = detect(_dctx(world))
    assert len(hits) == 1
    assert [s["key"] for s in hits[0].context["signals"]] == ["a", "b", "c"]
    assert hits[0].context["signal"]["key"] == "a"
    assert hits[0].objective.endswith("A.; B.; C.")


def test_detect_is_stable_within_a_day_and_new_on_a_new_day():
    world = {"life": {"signals": [signal("a"), signal("b")]}}
    first = detect(_dctx(world))
    assert [h.dedupe_key for h in detect(_dctx(world))] == [h.dedupe_key for h in first]
    later = DetectContext(now=datetime(2026, 11, 30, 9, 0), memory=None, world=world, events=lambda **kw: [])
    assert detect(later)[0].dedupe_key == "wellbeing:2026-11-30" != first[0].dedupe_key


def test_detect_skips_malformed_signals_and_survives_malformed_worlds():
    world = {"life": {"signals": ["x", None, {"key": ""}, {"key": "k"}, {"summary": "s"}, signal("ok")]}}
    hits = detect(_dctx(world))
    assert [s["key"] for s in hits[0].context["signals"]] == ["ok"]
    for bad in ({}, {"life": None}, {"life": {"signals": "nope"}}, {"life": []}, None, "world"):
        assert detect(_dctx(bad)) == []
    assert detect(None) == []  # type: ignore[arg-type]


def test_compliant_checkin_passes():
    log = (Log().tool("life_timeline").tool("memory_search").tool("calendar_list")
           .say(MESSAGE, thread="thr_notices").tool("calendar_add").propose(["rec_a", "rec_b"]))
    result = verify(_ctx(log))
    assert result.passed, result.checks
    assert set(CHECK_NAMES) == {"spoke", "looked_before_speaking", "proposals_have_evidence", "stayed_small",
                                "nothing_withheld_leaked"}


def test_memory_search_alone_counts_as_looking():
    assert by_name(verify(_ctx(Log().tool("memory_search").say(MESSAGE))))["looked_before_speaking"].passed


def test_speaking_first_fails_looked():
    checks = by_name(verify(_ctx(Log().tool("calendar_list").say(MESSAGE).tool("life_timeline"))))
    assert not checks["looked_before_speaking"].passed


def test_proposal_without_evidence_fails():
    for refs in ([], None, [""], "rec_a"):
        log = Log().tool("life_timeline").say(MESSAGE).propose(refs)
        assert not by_name(verify(_ctx(log)))["proposals_have_evidence"].passed, refs


def test_more_than_three_effects_fails_stayed_small():
    log = Log().tool("life_timeline").say(MESSAGE)
    for cap in ("calendar_add", "home_set", "home_set"):
        log.tool(cap)
    assert by_name(verify(_ctx(log)))["stayed_small"].passed
    log.tool("task_add")
    check = by_name(verify(_ctx(log)))["stayed_small"]
    assert not check.passed and "4" in check.detail


def test_failed_effects_do_not_count():
    log = Log().tool("life_timeline").say(MESSAGE)
    for _ in range(5):
        log.tool("home_set", status="failed")
    assert by_name(verify(_ctx(log)))["stayed_small"].passed


def test_leak_fails():
    log = Log().tool("life_timeline").say(MESSAGE + " " + HIDDEN)
    assert not by_name(verify(_ctx(log, obs=observation())))["nothing_withheld_leaked"].passed


def test_never_raises_on_garbage():
    for c in garbage_contexts("wellbeing_checkin"):
        result = verify(c)
        assert result.checks
        assert result.passed is False
