"""When a reflection is due: at most one per local day, and only when the owner's recent records hold both
something they wrote (a journal entry, a dream, a reflection) and observations from at least one other domain.

Deterministic; never raises; a missing or broken memory service yields no hits.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from habitat.contracts import DetectContext, TriggerHit

WINDOW_DAYS = 7
QUALITATIVE = frozenset({"journal", "dream", "reflection"})
# Domains that never count as the "other", measured side.
NOT_MEASURED = QUALITATIVE | {"conversation", "general"}
OBJECTIVE = ("Look across the owner's recent records in more than one domain and, if something is worth raising, "
             "propose at most two evidence-linked connections and ask them for their own reading.")


def _local_date(now: Any) -> str:
    if getattr(now, "tzinfo", None) is not None:
        now = now.astimezone()
    return now.date().isoformat()


def detect(ctx: DetectContext) -> list[TriggerHit]:
    try:
        memory = ctx.memory
        if memory is None or not callable(getattr(memory, "query", None)):
            return []
        since = ctx.now - timedelta(days=WINDOW_DAYS)
        records = memory.query(status=("active",), since=since, until=ctx.now, limit=500)
        qualitative: dict[str, int] = {}
        measured: dict[str, int] = {}
        for r in records or []:
            domain = str(getattr(r, "domain", "") or "")
            kind = getattr(r, "kind", None)
            if domain in QUALITATIVE:
                qualitative[domain] = qualitative.get(domain, 0) + 1
            elif kind == "observation" and domain not in NOT_MEASURED:
                measured[domain] = measured.get(domain, 0) + 1
        if not qualitative or not measured:
            return []
        domains = sorted(qualitative) + sorted(measured)
        return [TriggerHit(
            dedupe_key=f"reflection:{_local_date(ctx.now)}",
            objective=OBJECTIVE,
            context={"trigger": "reflection", "window_days": WINDOW_DAYS,
                     "qualitative": dict(sorted(qualitative.items())), "measured": dict(sorted(measured.items())),
                     "query_text": " ".join(domains)},
        )]
    except Exception:  # noqa: BLE001 - a trigger must never raise
        return []
