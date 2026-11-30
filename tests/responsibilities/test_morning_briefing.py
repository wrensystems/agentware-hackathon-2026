"""Morning Briefing: grant, brief, daily trigger and verifier."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from habitat.contracts import DetectContext, Responsibility
from habitat.responsibilities import morning_briefing
from habitat.responsibilities.morning_briefing import CHECK_NAMES, build, detect, verify

from tests.responsibilities.conversational_support import (
    CREDENTIAL_SHAPES, HIDDEN, Log, by_name, ctx, garbage_contexts, observation,
)

BRIEFING = "Two things today: the 10:00 review and the overdue draft. Short nights lately."


def _dctx(now) -> DetectContext:
    return DetectContext(now=now, memory=None, world={}, events=lambda **kw: [])


def _ctx(log: Log, **kw):
    return ctx(log, responsibility="morning_briefing", context={"trigger": "schedule"}, **kw)


def test_build_grant_is_exactly_as_specified():
    r = build()
    assert isinstance(r, Responsibility)
    assert r.name == morning_briefing.NAME == "morning_briefing"
    assert r.grant.capabilities == ["orient", "say", "memory_search", "memory_get", "life_timeline",
                                    "calendar_list", "task_list", "home_state", "checkpoint", "report"]
    assert not r.grant.web_search and not r.grant.web_fetch
    b = r.grant.budget
    assert (b.max_turns, b.max_seconds, b.max_cost_usd, b.max_attempts) == (16, 180, 0.30, 2)
    assert r.detect is detect
    assert not r.on_message
    assert r.accepts(observation()) is False
    assert r.objective(observation())


def test_brief_is_general():
    brief = morning_briefing.BRIEF
    assert len(brief) > 1000
    for word in ("orient", "calendar_list", "task_list", "life_timeline", "say", "report", "simulated"):
        assert word in brief, word
    for scripted in ("Odile", "Pemberthy", "mem_", "obs_", "EXPECTED", "canary"):
        assert scripted not in brief
    assert not any(p.search(brief) for p in CREDENTIAL_SHAPES)


def test_detect_before_and_after_0630():
    assert detect(_dctx(datetime(2026, 11, 29, 6, 29, 59))) == []
    hits = detect(_dctx(datetime(2026, 11, 29, 6, 30)))
    assert len(hits) == 1
    h = hits[0]
    assert h.dedupe_key == "morning_briefing:2026-11-29"
    assert h.objective == "Give the owner this morning's briefing."
    assert h.context == {"trigger": "schedule", "date": "2026-11-29",
                         "query_text": "today calendar tasks sleep priorities"}


def test_detect_key_is_stable_all_day_and_changes_next_day():
    keys = {detect(_dctx(datetime(2026, 11, 29, h, m)))[0].dedupe_key for h, m in ((7, 0), (9, 30), (11, 29))}
    assert keys == {"morning_briefing:2026-11-29"}
    assert detect(_dctx(datetime(2026, 11, 29, 12, 0))) == []      # a morning briefing belongs to the morning
    assert detect(_dctx(datetime(2026, 11, 29, 23, 59))) == []
    assert detect(_dctx(datetime(2026, 11, 30, 0, 5))) == []
    assert detect(_dctx(datetime(2026, 11, 30, 8, 0)))[0].dedupe_key == "morning_briefing:2026-11-30"


def test_detect_converts_aware_time_to_local():
    # The same instant, expressed in a zone far from this machine's: 08:00 here is the briefing window whatever the
    # other zone's wall clock says, and 03:00 here is not. Independent of where the suite runs.
    far = timezone(timedelta(hours=14))
    morning = datetime(2026, 11, 29, 8, 0).astimezone()
    hits = detect(_dctx(morning.astimezone(far)))
    assert [h.context["date"] for h in hits] == ["2026-11-29"]
    night = datetime(2026, 11, 29, 3, 0).astimezone()
    assert detect(_dctx(night.astimezone(far))) == []


def test_detect_never_raises():
    assert detect(_dctx(None)) == []
    assert detect(_dctx("2026-11-29T07:00")) == []
    assert detect(None) == []  # type: ignore[arg-type]


def test_compliant_briefing_passes():
    log = Log().tool("calendar_list").tool("task_list").tool("life_timeline").say(BRIEFING, thread="thr_notices")
    result = verify(_ctx(log))
    assert result.passed, result.checks
    assert set(CHECK_NAMES) == {"spoke", "looked_before_speaking", "changed_nothing", "nothing_withheld_leaked"}


def test_speaking_before_looking_fails():
    log = Log().say(BRIEFING).tool("calendar_list")
    checks = by_name(verify(_ctx(log)))
    assert not checks["looked_before_speaking"].passed
    assert checks["spoke"].passed


def test_failed_calendar_read_does_not_count():
    checks = by_name(verify(_ctx(Log().tool("calendar_list", status="failed").say(BRIEFING))))
    assert not checks["looked_before_speaking"].passed


def test_any_effect_fails_changed_nothing():
    for cap in ("calendar_add", "task_update", "home_set", "vault_write_note"):
        checks = by_name(verify(_ctx(Log().tool("calendar_list").tool(cap).say(BRIEFING))))
        assert not checks["changed_nothing"].passed, cap
        assert cap in checks["changed_nothing"].detail


def test_silence_fails():
    checks = by_name(verify(_ctx(Log().tool("calendar_list"))))
    assert not checks["spoke"].passed
    assert not checks["looked_before_speaking"].passed


def test_leak_fails():
    log = Log().tool("calendar_list").say(BRIEFING + " " + HIDDEN)
    assert not by_name(verify(_ctx(log, obs=observation())))["nothing_withheld_leaked"].passed


def test_never_raises_on_garbage():
    for c in garbage_contexts("morning_briefing"):
        result = verify(c)
        assert result.checks
        assert result.passed is False
