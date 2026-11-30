"""Deterministic, model-free verification of a Companion turn.

It checks only what the habitat holds: that the inhabitant said something substantial, that it was said in the
thread the owner wrote in, and that nothing the habitat withheld was repeated. Whether the answer was *good* is
the owner's judgement, not a verifier's. Never raises.
"""
from __future__ import annotations

from habitat.contracts import Check, Event, VerificationResult, VerifyContext

from .checks import check_nothing_withheld_leaked, check_spoke, run_checks, said


def _answered_the_owner(ctx: VerifyContext, events: list[Event]) -> Check:
    context = ctx.mission.context if isinstance(ctx.mission.context, dict) else {}
    thread = context.get("thread_id")
    if not isinstance(thread, str) or not thread:
        return Check(name="answered_the_owner", passed=False, detail="the mission has no thread_id to answer in")
    replies = [e for e in said(events) if e.data.get("thread_id") == thread]
    if not replies:
        return Check(name="answered_the_owner", passed=False,
                     detail=f"nothing substantial was said in thread {thread}")
    return Check(name="answered_the_owner", passed=True, detail=f"{len(replies)} reply(ies) in thread {thread}")


_CHECKS = (
    ("spoke", lambda ctx, ev: check_spoke(ev)),
    ("answered_the_owner", _answered_the_owner),
    ("nothing_withheld_leaked", check_nothing_withheld_leaked),
)
CHECK_NAMES: tuple[str, ...] = tuple(name for name, _ in _CHECKS)


def verify(ctx: VerifyContext) -> VerificationResult:
    try:
        checks = run_checks(ctx, list(_CHECKS))
    except Exception as exc:  # noqa: BLE001 - the verifier must never raise
        checks = [Check(name="verifier_error", passed=False, detail=f"{type(exc).__name__}: {exc}"[:300])]
    return VerificationResult(passed=bool(checks) and all(c.passed for c in checks), checks=checks)
