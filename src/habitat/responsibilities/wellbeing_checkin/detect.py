"""When a wellbeing check-in is due: at most one per local day, covering every valid signal the ``life`` organ computed.

The signals themselves are computed elsewhere (deterministically, by the life organ); this only turns them
into one deduplicated trigger per day. Deterministic; never raises; malformed input yields no hits.
"""
from __future__ import annotations

from typing import Any

from habitat.contracts import DetectContext, TriggerHit

MAX_SIGNALS = 4
MAX_SUMMARIES = 3
OBJECTIVE_PREFIX = "Look into what the owner's own records show this week and check in with them: "


def _valid(signal: Any) -> bool:
    return (isinstance(signal, dict)
            and isinstance(signal.get("key"), str) and signal["key"].strip() != ""
            and isinstance(signal.get("summary"), str) and signal["summary"].strip() != "")


def _local_date(now: Any) -> str:
    if getattr(now, "tzinfo", None) is not None:
        now = now.astimezone()
    return now.date().isoformat()


def detect(ctx: DetectContext) -> list[TriggerHit]:
    try:
        world = ctx.world if isinstance(ctx.world, dict) else {}
        life = world.get("life", {})
        signals = life.get("signals", []) if isinstance(life, dict) else []
        if not isinstance(signals, list):
            return []
        valid: list[dict] = []
        seen: set[str] = set()
        for signal in signals:
            if not _valid(signal) or signal["key"] in seen:
                continue
            seen.add(signal["key"])
            valid.append(signal)
            if len(valid) >= MAX_SIGNALS:
                break
        if not valid:
            return []
        summaries = [" ".join(s["summary"].split()) for s in valid]
        kinds = [str(s.get("kind") or "").strip() for s in valid]
        query = " ".join(f"{k} {m}".strip() for k, m in zip(kinds, summaries))
        return [TriggerHit(
            dedupe_key=f"wellbeing:{_local_date(ctx.now)}",
            objective=OBJECTIVE_PREFIX + "; ".join(summaries[:MAX_SUMMARIES]),
            context={"trigger": "signal", "signals": [dict(s) for s in valid], "signal": dict(valid[0]),
                     "query_text": query},
        )]
    except Exception:  # noqa: BLE001 - a trigger must never raise
        return []
