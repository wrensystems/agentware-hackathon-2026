"""Deterministic summaries of the owner's records: time series and signals.

These describe data; they never diagnose or explain. A signal says what the numbers did ("mean sleep over the
last 3 nights was 5.3 h against 6.9 h for the preceding 14"), not why, and not what the owner should do.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Sequence

from habitat.contracts.memory import MemoryRecord, MemoryService

EPISTEMIC_NOTE = (
    "Observations are evidence (a device or log showed this); self-reports are the owner's own words or ratings; "
    "interpretations are someone's hypothesis, and 'proposed' ones are not the owner's settled view."
)

DEFAULT_METRIC = {
    "sleep": "sleep_hours",
    "physiology": "hrv_ms",
    "activity": "steps",
    "nutrition": "caffeine_mg",
    "reflection": "mood",
}


@dataclass(frozen=True)
class Point:
    day: date
    value: float
    record_id: str
    unit: str


def tag_value(tags: Sequence[str], prefix: str) -> str | None:
    for t in tags:
        if t.startswith(prefix + ":"):
            return t[len(prefix) + 1:]
    return None


def _point(r: MemoryRecord) -> Point | None:
    raw = tag_value(r.tags, "value")
    if raw is None or r.occurred_at is None:
        return None
    try:
        v = float(raw)
    except ValueError:
        return None
    return Point(r.occurred_at.date(), v, r.id, tag_value(r.tags, "unit") or "")


def metric_records(memory: MemoryService, domain: str) -> list[MemoryRecord]:
    """Active records in ``domain`` that carry a numeric ``value`` tag (observations, and self-rated scores)."""
    records = memory.query(kinds=["observation", "self_report"], domains=[domain], status=("active",), limit=100_000)
    return [r for r in records if tag_value(r.tags, "value") is not None]


def series(
    memory: MemoryService, domain: str, metric: str, *, start: date | None = None, end: date | None = None
) -> list[Point]:
    """One point per day (the most recently created record wins), oldest first."""
    by_day: dict[date, tuple[datetime, Point]] = {}
    for r in metric_records(memory, domain):
        if tag_value(r.tags, "metric") != metric:
            continue
        p = _point(r)
        if p is None or (start is not None and p.day < start) or (end is not None and p.day > end):
            continue
        prev = by_day.get(p.day)
        if prev is None or (r.created_at, r.id) > (prev[0], prev[1].record_id):
            by_day[p.day] = (r.created_at, p)
    return [by_day[d][1] for d in sorted(by_day)]


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def _r(v: float) -> float:
    return round(v, 2)


def trend(values: Sequence[float]) -> str:
    """Last-3 mean against the mean of everything before it: a change of 5% or more is rising / falling."""
    if len(values) < 4:
        return "insufficient_data"
    recent, earlier = _mean(values[-3:]), _mean(values[:-3])
    scale = abs(earlier) if earlier else 1.0
    delta = (recent - earlier) / scale
    if delta >= 0.05:
        return "rising"
    if delta <= -0.05:
        return "falling"
    return "flat"


def timeline(memory: MemoryService, *, domain: str, days: int, metric: str | None, today: date) -> dict[str, Any]:
    records = metric_records(memory, domain)
    if metric is None:
        metric = DEFAULT_METRIC.get(domain)
        available = sorted({tag_value(r.tags, "metric") or "" for r in records} - {""})
        if metric not in available:
            metric = available[0] if available else None
    start = today - timedelta(days=days - 1)
    points = series(memory, domain, metric, start=start, end=today) if metric else []
    values = [p.value for p in points]
    summary: dict[str, Any] = {"n": len(values)}
    if values:
        summary.update(
            mean=_r(_mean(values)), min=_r(min(values)), max=_r(max(values)),
            last_3_mean=_r(_mean(values[-3:])), trend=trend(values),
        )
    return {
        "domain": domain,
        "metric": metric,
        "unit": points[0].unit if points else None,
        "days": days,
        "points": [{"date": p.day.isoformat(), "value": p.value, "record_id": p.record_id} for p in points],
        "summary": summary,
        "note": (
            f"Computed by the habitat from {len(points)} records. A summary of evidence, not a conclusion. "
            + EPISTEMIC_NOTE
        ),
    }


# --------------------------------------------------------------------------------------------------- signals

WINDOW = 17   # last 3 + preceding 14


def _recent_vs_prior(points: list[Point]) -> tuple[list[Point], list[Point]]:
    return points[-3:], points[:-3]


def _sleep_debt(memory: MemoryService, today: date) -> dict[str, Any] | None:
    pts = series(memory, "sleep", "sleep_hours", start=today - timedelta(days=WINDOW - 1), end=today)
    if len(pts) < 10:
        return None
    last, prior = _recent_vs_prior(pts)
    a, b = _mean([p.value for p in last]), _mean([p.value for p in prior])
    if b - a < 1.0:
        return None
    return {
        "key": f"sleep_debt:{today.isoformat()}",
        "kind": "sleep_debt",
        "summary": (f"Mean sleep over the last 3 nights was {a:.1f} h against {b:.1f} h for the preceding "
                    f"{len(prior)} nights."),
        "evidence": [p.record_id for p in last],
        "window_days": WINDOW,
    }


def _low_recovery(memory: MemoryService, today: date) -> dict[str, Any] | None:
    pts = series(memory, "physiology", "hrv_ms", start=today - timedelta(days=WINDOW - 1), end=today)
    if len(pts) < 10:
        return None
    last, prior = _recent_vs_prior(pts)
    a, b = _mean([p.value for p in last]), _mean([p.value for p in prior])
    if b <= 0 or (b - a) / b < 0.15:
        return None
    return {
        "key": f"low_recovery:{today.isoformat()}",
        "kind": "low_recovery",
        "summary": (f"Mean HRV over the last 3 readings was {a:.0f} ms against {b:.0f} ms for the preceding "
                    f"{len(prior)} ({(b - a) / b:.0%} lower)."),
        "evidence": [p.record_id for p in last],
        "window_days": WINDOW,
    }


def _mood_dip(memory: MemoryService, today: date) -> dict[str, Any] | None:
    pts = series(memory, "reflection", "mood", start=today - timedelta(days=WINDOW - 1), end=today)
    if len(pts) < 7:
        return None
    last = pts[-3:]
    a = _mean([p.value for p in last])
    if a > 2.5:
        return None
    return {
        "key": f"mood_dip:{today.isoformat()}",
        "kind": "mood_dip",
        "summary": (f"The owner's own mood ratings averaged {a:.1f} of 5 over the last 3 ratings "
                    f"({len(pts)} ratings in the last {WINDOW} days)."),
        "evidence": [p.record_id for p in last],
        "window_days": WINDOW,
    }


def _journal_gap(memory: MemoryService, today: date) -> dict[str, Any] | None:
    entries = [r for r in memory.query(kinds=["self_report"], domains=["journal"], status=("active",), limit=100_000)
               if r.occurred_at is not None and r.occurred_at.date() <= today]
    if not entries:
        return None
    days = sorted({r.occurred_at.date() for r in entries})  # type: ignore[union-attr]
    last = days[-1]
    gap = (today - last).days
    if gap < 7:
        return None
    before = [d for d in days if last - timedelta(days=28) <= d <= last]
    if len(before) < 3:
        return None   # no period of regular entries to break
    last_ids = [r.id for r in entries if r.occurred_at.date() == last]  # type: ignore[union-attr]
    return {
        "key": f"long_gap_in_journal:{today.isoformat()}",
        "kind": "long_gap_in_journal",
        "summary": (f"No journal entry for {gap} days; the last was on {last.isoformat()}, after {len(before)} "
                    f"entries in the 28 days before it."),
        "evidence": sorted(last_ids),
        "window_days": gap,
    }


def compute_signals(memory: MemoryService, now: datetime) -> list[dict[str, Any]]:
    today = now.date()
    found = [f(memory, today) for f in (_sleep_debt, _low_recovery, _mood_dip, _journal_gap)]
    return [s for s in found if s is not None]
