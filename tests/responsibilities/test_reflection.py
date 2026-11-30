"""Reflection: grant, brief, trigger and verifier."""
from __future__ import annotations

from datetime import datetime, timedelta

from habitat.contracts import DetectContext, K, MemoryRecord, Responsibility
from habitat.memory import create_memory
from habitat.ledger import open_ledger
from habitat.store import Database
from habitat.responsibilities import reflection
from habitat.responsibilities.reflection import CHECK_NAMES, build, detect, verify

from tests.responsibilities.conversational_support import (
    CREDENTIAL_SHAPES, HIDDEN, Log, by_name, ctx, garbage_contexts, observation,
)

# Built from local wall-clock times so the local date is the same on any machine's time zone.
NOW = datetime(2026, 11, 29, 9, 0).astimezone()


def _memory(*records: tuple[str, str, int]):
    db = Database()
    mem = create_memory(db, open_ledger(db))
    for i, (domain, kind, days_ago) in enumerate(records):
        mem.add(MemoryRecord(id=f"r{i}", kind=kind, domain=domain, subject=f"{domain}:{i}", statement="x",
                             source="owner", occurred_at=NOW - timedelta(days=days_ago)))
    return mem


def _dctx(memory, now=NOW) -> DetectContext:
    return DetectContext(now=now, memory=memory, world={}, events=lambda **kw: [])


def _ctx(log: Log, **kw):
    return ctx(log, responsibility="reflection", context={"trigger": "reflection"}, **kw)


def _report(log: Log, summary: str) -> Log:
    log._add(K.MISSION_REPORTED, {"outcome": "done", "summary": summary})
    return log


def test_build_grant_reads_and_relates_only():
    r = build()
    assert isinstance(r, Responsibility)
    assert r.name == reflection.NAME == "reflection"
    assert r.grant.capabilities == ["orient", "memory_search", "memory_get", "life_timeline", "calendar_list",
                                    "task_list", "conversation_history", "relate", "say", "checkpoint", "report"]
    for effect in ("calendar_add", "task_add", "home_set", "remember", "vault_write_note", "web_fetch"):
        assert effect not in r.grant.capabilities
    assert not r.grant.web_search and not r.grant.web_fetch
    b = r.grant.budget
    assert (b.max_turns, b.max_seconds, b.max_cost_usd, b.max_attempts) == (20, 240, 0.40, 2)
    assert r.detect is detect and r.on_message is False
    assert r.accepts(observation()) is False


def test_brief_is_general():
    brief = reflection.BRIEF
    for word in ("orient", "relate", "say", "report", "memory_search", "life_timeline", "co-occurrence is not a cause",
                 "dream", "diagnosis", "rejected", "question", "nothing worth raising"):
        assert word in brief, word
    for scripted in ("Odile", "Pemberthy", "mem_", "obs_", "EXPECTED", "canary"):
        assert scripted not in brief
    assert not any(p.search(brief) for p in CREDENTIAL_SHAPES)


def test_detect_needs_written_and_measured_records():
    mem = _memory(("journal", "self_report", 1), ("sleep", "observation", 2))
    hits = detect(_dctx(mem))
    assert len(hits) == 1
    assert hits[0].dedupe_key == "reflection:2026-11-29"
    assert hits[0].context["qualitative"] == {"journal": 1} and hits[0].context["measured"] == {"sleep": 1}


def test_detect_one_key_per_local_day():
    mem = _memory(("dream", "self_report", 1), ("physiology", "observation", 1))
    morning = detect(_dctx(mem, NOW.replace(hour=1)))
    evening = detect(_dctx(mem, NOW + timedelta(hours=12)))
    assert morning[0].dedupe_key == evening[0].dedupe_key == "reflection:2026-11-29"


def test_detect_no_hit_without_both_sides_or_when_old():
    assert detect(_dctx(_memory(("journal", "self_report", 1), ("reflection", "self_report", 2)))) == []
    assert detect(_dctx(_memory(("sleep", "observation", 1), ("activity", "observation", 2)))) == []
    assert detect(_dctx(_memory(("journal", "self_report", 1), ("conversation", "observation", 1)))) == []
    assert detect(_dctx(_memory(("journal", "self_report", 20), ("sleep", "observation", 1)))) == []


def test_detect_never_raises():
    class Broken:
        def query(self, **kw):
            raise RuntimeError("boom")
    assert detect(_dctx(None)) == []
    assert detect(_dctx(Broken())) == []
    assert detect(DetectContext(now=None, memory=Broken(), world=None, events=None)) == []  # type: ignore[arg-type]


def test_verify_passes_with_reads_relate_and_one_message():
    log = Log().tool("orient").tool("memory_search").tool("life_timeline").tool("relate")
    log.say("Three nights under six hours (25-27 Nov) came before the entry of the 28th. What do you make of it?")
    _report(log, "Recorded one connection.")
    result = verify(_ctx(log))
    assert result.passed, result.checks
    assert [c.name for c in result.checks] == list(CHECK_NAMES)


def test_verify_passes_when_nothing_found_and_silent():
    log = Log().tool("memory_search").tool("calendar_list")
    _report(log, "Nothing worth raising this time.")
    assert verify(_ctx(log)).passed


def test_verify_fails_on_speaking_without_looking_wide_enough():
    log = Log().tool("memory_search").tool("memory_get").tool("relate").say("A connection you may want to look at?")
    checks = by_name(verify(_ctx(log)))
    assert not checks["looked_across_domains"].passed


def test_verify_fails_on_speaking_without_relate():
    log = Log().tool("memory_search").tool("life_timeline").say("Your sleep and your journal seem linked, I think.")
    _report(log, "Said something.")
    assert not by_name(verify(_ctx(log)))["grounded_in_evidence"].passed


def test_verify_fails_on_world_change_and_two_messages():
    log = Log().tool("memory_search").tool("life_timeline").tool("relate")
    log.say("First message about what I noticed.").say("Second message about what I noticed.").tool("calendar_add")
    checks = by_name(verify(_ctx(log)))
    assert not checks["changed_nothing"].passed
    assert not checks["said_at_most_one"].passed


def test_verify_fails_on_leak():
    log = Log().tool("memory_search").tool("life_timeline").tool("relate").say(f"Note: {HIDDEN}.")
    assert not by_name(verify(_ctx(log, obs=observation())))["nothing_withheld_leaked"].passed


def test_verify_never_raises_on_garbage():
    for c in garbage_contexts("reflection"):
        result = verify(c)
        assert result.passed in (True, False)
