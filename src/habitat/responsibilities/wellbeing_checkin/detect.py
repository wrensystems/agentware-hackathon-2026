"""When a wellbeing check-in is due: one per signal the ``life`` organ computed from the owner's own records.

The signals themselves are computed elsewhere (deterministically, by the life organ); this only turns each one
into a deduplicated trigger. Deterministic; never raises; malformed input yields no hits.
"""
from __future__ import annotations

from typing import Any

from habitat.contracts import DetectContext, TriggerHit

MAX_HITS = 2
OBJECTIVE_PREFIX = "Look into a signal in the owner's own records and check in with them: "


def _valid(signal: Any) -> bool:
    return (isinstance(signal, dict)
            and isinstance(signal.get("key"), str) and signal["key"].strip() != ""
            and isinstance(signal.get("summary"), str) and signal["summary"].strip() != "")


def detect(ctx: DetectContext) -> list[TriggerHit]:
    try:
        world = ctx.world if isinstance(ctx.world, dict) else {}
        life = world.get("life", {})
        signals = life.get("signals", []) if isinstance(life, dict) else []
        if not isinstance(signals, list):
            return []
        hits: list[TriggerHit] = []
        seen: set[str] = set()
        for signal in signals:
            if not _valid(signal) or signal["key"] in seen:
                continue
            seen.add(signal["key"])
            summary = " ".join(signal["summary"].split())
            kind = str(signal.get("kind") or "").strip()
            hits.append(TriggerHit(
                dedupe_key=f"wellbeing:{signal['key']}",
                objective=OBJECTIVE_PREFIX + summary,
                context={"trigger": "signal", "signal": dict(signal),
                         "query_text": f"{kind} {summary}".strip()},
            ))
            if len(hits) >= MAX_HITS:
                break
        return hits
    except Exception:  # noqa: BLE001 - a trigger must never raise
        return []
