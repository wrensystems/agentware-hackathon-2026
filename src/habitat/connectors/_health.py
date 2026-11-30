"""health-import: an import path for health and habit data, NOT an integration with any health service.

Accepts what the life organ already ingests (wide CSV with a ``date`` column, journal Markdown, JSON records) and one
extra long format: CSV with header ``date,metric,value,unit[,source]``. Long rows are validated, reshaped into the
life organ's wide CSV convention, and ingested through ``life.ingest``.
"""
from __future__ import annotations

import csv
import io
from typing import Any

from habitat.contracts.connectors import ConnectionStatus

from ._base import action, arg, info

try:
    from habitat.life._ingest import METRICS
except ImportError:  # the life organ is optional
    METRICS = {}

LONG_HEADER = ["date", "metric", "value", "unit"]
MAX_ROWS = 20_000

# Unit spellings accepted for a metric's canonical unit (canonical names come from the life organ).
UNIT_ALIASES = {
    "hours": {"hours", "hour", "h", "hr", "hrs"},
    "score": {"score", "points", ""},
    "clock_hours": {"clock_hours", "clock", "hh:mm", "time"},
    "bpm": {"bpm", "beats/min", "count/min"},
    "ms": {"ms", "milliseconds"},
    "steps": {"steps", "count", "step"},
    "minutes": {"minutes", "min", "mins"},
    "kcal": {"kcal", "calories", "cal"},
    "g": {"g", "grams", "gram"},
    "mg": {"mg", "milligrams"},
    "units": {"units", "unit", "uk_units"},
    "rating_1_5": {"rating_1_5", "rating", "1-5", ""},
    "text": {"text", ""},
}


def parse_long_csv(filename: str, content: str) -> tuple[dict[str, dict[str, dict[str, str]]], int, list[str]]:
    """Return ({source: {date: {metric: value}}}, bad_rows, diagnostics). Never raises."""
    groups: dict[str, dict[str, dict[str, str]]] = {}
    bad = 0
    diags: list[str] = []
    try:
        rows = list(csv.reader(io.StringIO(content.lstrip("﻿"))))
    except csv.Error as exc:
        return {}, 0, [f"{filename}: not readable as CSV ({exc})"]
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return {}, 0, [f"{filename}: empty file"]
    header = [h.strip().lower() for h in rows[0]]
    has_source = len(header) > 4 and header[4] == "source"
    if len(rows) - 1 > MAX_ROWS:
        diags.append(f"{filename}: only the first {MAX_ROWS} rows were read")
    for line_no, row in enumerate(rows[1:MAX_ROWS + 1], start=2):
        cells = [c.strip() for c in row]
        if len(cells) < 4:
            bad += 1
            diags.append(f"{filename} line {line_no}: expected date,metric,value,unit; row skipped")
            continue
        date, metric, value, unit = cells[0], cells[1].lower(), cells[2], cells[3].lower()
        source = (cells[4] if has_source and len(cells) > 4 else "") or "unspecified"
        m = METRICS.get(metric)
        if m is None:
            bad += 1
            diags.append(f"{filename} line {line_no}: unknown metric {metric!r}; row skipped")
            continue
        if not value:
            bad += 1
            diags.append(f"{filename} line {line_no}: empty value; row skipped")
            continue
        if unit not in UNIT_ALIASES.get(m.unit, {m.unit}) and unit != m.unit:
            bad += 1
            diags.append(f"{filename} line {line_no}: unit {unit!r} does not match {metric} ({m.unit}); row skipped")
            continue
        if not m.text and not m.clock:
            try:
                float(value)
            except ValueError:
                bad += 1
                diags.append(f"{filename} line {line_no}: value {value!r} is not a number; row skipped")
                continue
        day = groups.setdefault(source, {}).setdefault(date, {})
        if metric in day:
            diags.append(f"{filename} line {line_no}: second {metric} for {date} from {source}; first kept")
            continue
        day[metric] = value
    return groups, bad, diags


def to_wide_csv(days: dict[str, dict[str, str]]) -> str:
    metrics = sorted({m for values in days.values() for m in values})
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["date", *metrics])
    for date in days:
        w.writerow([date, *(days[date].get(m, "") for m in metrics)])
    return buf.getvalue()


def is_long_format(content: str) -> bool:
    first = content.lstrip("﻿").splitlines()[0] if content.strip() else ""
    return [h.strip().lower() for h in first.split(",")][:4] == LONG_HEADER


class HealthImportConnector:
    name = "health-import"

    def __init__(self, life: Any):
        self._life = life

    def info(self) -> dict[str, Any]:
        detail = {
            "Not connected": "Apple Health, Health Connect, Garmin, WHOOP, MyFitnessPal",
            "Accepted": "life-organ CSV (date column + metric columns), journal Markdown, JSON records, "
                        "and long CSV: date,metric,value,unit[,source]",
            "Metrics": ", ".join(sorted(METRICS)) or "(life organ not present)",
            "Format": "see docs/CONNECTORS.md",
        }
        if not self._life:
            return info(name=self.name, title="Health data import", territory="life", status=ConnectionStatus.ERROR,
                        access="none", summary="The life organ is not present, so nothing can be imported.",
                        detail=detail)
        return info(
            name=self.name, title="Health data import", territory="life", status=ConnectionStatus.AVAILABLE,
            access="read",
            summary="An import format, not an integration: Apple Health, Health Connect, Garmin, WHOOP and "
                    "MyFitnessPal are not connected. You can import a file in a documented format.",
            detail=detail,
            actions=[action("import", "Import a file", [arg("filename", "File name"),
                                                        arg("content", "File content", "text")])])

    def act(self, action_name: str, args: dict[str, Any]) -> dict[str, Any]:
        if action_name != "import":
            raise KeyError(action_name)
        if not self._life:
            raise ValueError("the life organ is not present")
        filename, content = args.get("filename"), args.get("content")
        if not isinstance(filename, str) or not filename.strip():
            raise ValueError("filename is required")
        if not isinstance(content, str):
            raise ValueError("content must be text")
        filename = filename.strip().replace("\\", "/").rsplit("/", 1)[-1]
        if filename.lower().endswith(".csv") and is_long_format(content):
            groups, bad, diags = parse_long_csv(filename, content)
            added = skipped = 0
            for source, days in groups.items():
                tags = ["connector:health-import", f"source:{source}"]
                result = self._life.ingest(filename, to_wide_csv(days), extra_tags=tags)
                added += int(result.added)
                skipped += int(result.skipped)
                diags += list(result.diagnostics)
            return {"format": "long-csv", "records_added": added, "bad_rows": bad + skipped,
                    "sources": len(groups), "diagnostics": diags[:100]}
        result = self._life.ingest(filename, content, extra_tags=["connector:health-import"])
        return {"format": "life", "records_added": int(result.added), "bad_rows": int(result.skipped),
                "diagnostics": list(result.diagnostics)[:100]}
