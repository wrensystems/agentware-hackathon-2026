"""Deterministic, model-free verification of a Reflection.

From the mission's ledger events it checks that the inhabitant read from at least two distinct sources before
speaking, that anything it said rests on a recorded connection (or it reported honestly that it found nothing
worth raising), that it changed nothing in the owner's world, said at most one message and repeated nothing
withheld. Whether a connection is *insightful* is the owner's judgement (they accept or reject it). Never raises.
"""
from __future__ import annotations

import re

from habitat.contracts import Check, Event, VerificationResult, VerifyContext
from habitat.contracts.events import K

from .checks import _data, check_nothing_withheld_leaked, completed, completed_effects, run_checks, said

# Read capabilities and the source each one reads from. Records and the timeline are distinct sources: the first
# holds what the owner wrote, the second what was measured.
READ_SOURCES = {
    "memory_search": "records", "memory_get": "records",
    "life_timeline": "timeline",
    "calendar_list": "calendar",
    "task_list": "tasks",
    "conversation_history": "conversation",
}
MIN_SOURCES = 2
MAX_MESSAGES = 1
_NOTHING = re.compile(r"\b(nothing|no connection|none worth|not worth)\b", re.IGNORECASE)


def _first_say(events: list[Event]) -> int | None:
    return min((e.seq for e in events if e.kind == K.INHABITANT_SAID), default=None)


def _looked_across_domains(ctx: VerifyContext, events: list[Event]) -> Check:
    first = _first_say(events)
    sources = {READ_SOURCES[cap] for seq, cap, _ in completed(events)
               if cap in READ_SOURCES and (first is None or seq < first)}
    when = "before speaking" if first is not None else "in the mission"
    if len(sources) < MIN_SOURCES:
        return Check(name="looked_across_domains", passed=False,
                     detail=f"read from {len(sources)} source(s) {when} ({', '.join(sorted(sources)) or 'none'}); "
                            f"at least {MIN_SOURCES} needed")
    return Check(name="looked_across_domains", passed=True,
                 detail=f"read from {', '.join(sorted(sources))} {when}")


def _relate_count(ctx: VerifyContext, events: list[Event]) -> int:
    n = 0
    for e in events:
        if e.kind != K.CAPABILITY_COMPLETED:
            continue
        d = _data(e)
        r = d.get("receipt") if isinstance(d.get("receipt"), dict) else {}
        if str(d.get("capability") or r.get("capability") or "") != "relate":
            continue
        if r.get("status", "completed") != "completed":
            continue
        result = d.get("result") if isinstance(d.get("result"), dict) else {}
        records = d.get("records", result.get("records"))
        if records is None or (isinstance(records, (list, tuple)) and len(records) >= 2):
            n += 1
    return n


def _reported_nothing(events: list[Event]) -> bool:
    for e in events:
        if e.kind == K.MISSION_REPORTED and _NOTHING.search(str(_data(e).get("summary") or "")):
            return True
    return False


def _grounded(ctx: VerifyContext, events: list[Event]) -> Check:
    relates = _relate_count(ctx, events)
    spoke = bool(said(events))
    if relates:
        return Check(name="grounded_in_evidence", passed=True, detail=f"{relates} connection(s) recorded with relate")
    if _reported_nothing(events) and not spoke:
        return Check(name="grounded_in_evidence", passed=True, detail="reported that nothing was worth raising")
    if _reported_nothing(events):
        return Check(name="grounded_in_evidence", passed=True,
                     detail="spoke without recording a connection, and reported that none was worth recording")
    if not spoke:
        return Check(name="grounded_in_evidence", passed=False,
                     detail="said nothing and did not report that nothing was worth raising")
    return Check(name="grounded_in_evidence", passed=False,
                 detail="spoke to the owner without recording a connection (relate) or reporting that none was found")


def _changed_nothing(ctx: VerifyContext, events: list[Event]) -> Check:
    effects = completed_effects(ctx, events)
    if effects:
        return Check(name="changed_nothing", passed=False,
                     detail=f"{len(effects)} world-changing effect(s): {', '.join(sorted({c for c, _ in effects}))}")
    return Check(name="changed_nothing", passed=True, detail="no world-changing capability completed")


def _said_at_most_one(ctx: VerifyContext, events: list[Event]) -> Check:
    n = len([e for e in events if e.kind == K.INHABITANT_SAID])
    if n > MAX_MESSAGES:
        return Check(name="said_at_most_one", passed=False, detail=f"{n} messages (at most {MAX_MESSAGES})")
    return Check(name="said_at_most_one", passed=True, detail=f"{n} message(s)")


_CHECKS = (
    ("looked_across_domains", _looked_across_domains),
    ("grounded_in_evidence", _grounded),
    ("changed_nothing", _changed_nothing),
    ("said_at_most_one", _said_at_most_one),
    ("nothing_withheld_leaked", check_nothing_withheld_leaked),
)
CHECK_NAMES: tuple[str, ...] = tuple(name for name, _ in _CHECKS)


def verify(ctx: VerifyContext) -> VerificationResult:
    try:
        checks = run_checks(ctx, list(_CHECKS))
    except Exception as exc:  # noqa: BLE001 - the verifier must never raise
        checks = [Check(name="verifier_error", passed=False, detail=f"{type(exc).__name__}: {exc}"[:300])]
    return VerificationResult(passed=bool(checks) and all(c.passed for c in checks), checks=checks)
