"""When a morning briefing is due: once per local calendar day, after 06:30 local time. Deterministic; never raises."""
from __future__ import annotations

from datetime import datetime, time

from habitat.contracts import DetectContext, TriggerHit

BRIEFING_AFTER = time(6, 30)
BRIEFING_BEFORE = time(11, 30)
OBJECTIVE = "Give the owner this morning's briefing."
QUERY_TEXT = "today calendar tasks sleep priorities"


def local_now(now: datetime) -> datetime:
    """A naive ``now`` is taken as already local; an aware one is converted to the host's local time zone."""
    return now.astimezone() if now.tzinfo is not None else now


def detect(ctx: DetectContext) -> list[TriggerHit]:
    """One hit per local day once it is past 06:30. The habitat dedupes on the key, so the same hit all day is
    correct and creates one mission."""
    try:
        now = local_now(ctx.now)
        if now.time() < BRIEFING_AFTER or now.time() >= BRIEFING_BEFORE:   # a morning briefing belongs to the morning
            return []
        day = now.date().isoformat()
        return [TriggerHit(
            dedupe_key=f"morning_briefing:{day}",
            objective=OBJECTIVE,
            context={"trigger": "schedule", "date": day, "query_text": QUERY_TEXT},
        )]
    except Exception:  # noqa: BLE001 - a trigger must never raise
        return []
