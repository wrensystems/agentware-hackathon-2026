"""CSV and JSON: tolerant parsing plus integrity diagnostics. Data is evidence; nothing here is quarantined."""
from __future__ import annotations

import csv
import json
import re
import statistics
from datetime import date, datetime, timezone
from typing import Any

from ._builder import Builder

# --------------------------------------------------------------------------------------------- shared

_NUM = re.compile(r"^\s*([+-]?)\s*[£$€]?\s*([+-]?)(\d+(?:,\d{3})*(?:\.\d+)?|\d*\.\d+)\s*%?\s*$")
_ISO_LIKE = re.compile(r"^\d{4}-\d{1,2}-\d{1,2}(?:[T ].*)?$")


def to_number(s: Any) -> float | None:
    if isinstance(s, bool):
        return None
    if isinstance(s, (int, float)):
        return float(s)
    if not isinstance(s, str):
        return None
    m = _NUM.match(s)
    if not m:
        return None
    sign = -1.0 if "-" in (m.group(1) + m.group(2)) else 1.0
    return sign * float(m.group(3).replace(",", ""))


def parse_iso(s: str) -> datetime | None:
    """Parse an ISO date or timestamp; None if it is not a real one."""
    try:
        v = s.strip()
        if v.endswith("Z"):
            v = v[:-1] + "+00:00"
        if len(v) == 10:
            d = date.fromisoformat(v)
            return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
        dt = datetime.fromisoformat(v)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _fmt(x: float) -> str:
    return f"{x:.2f}" if abs(x - round(x)) > 1e-9 else str(int(round(x)))


# --------------------------------------------------------------------------------------------- CSV

_DELIMS = [",", ";", "\t", "|"]
_TOTAL_LABEL = re.compile(r"^\s*(grand\s+)?(total|totals|sum)\s*:?\s*$", re.I)
_NONNEG_WORDS = {"percent", "pct", "percentage", "humidity", "count", "qty", "quantity"}
_UNIT_COL = re.compile(r"^(unit|units|uom|currency|ccy|cur)$|_(unit|units|currency|ccy)$", re.I)
_TIME_COL = re.compile(r"time|date|timestamp|(^|_)at$|^ts$", re.I)
_BLOCKING = {"csv.unbalanced_quote", "csv.delimiter_mixed", "csv.column_count", "csv.duplicate_id", "date.impossible"}


def _split(line: str, delim: str) -> list[str]:
    try:
        return next(csv.reader([line], delimiter=delim))
    except (csv.Error, StopIteration):
        return line.split(delim)


def normalise_csv(text: str, b: Builder) -> dict[str, Any]:
    lines = text.split("\n")
    idx = next((i for i, ln in enumerate(lines) if ln.strip()), None)
    if idx is None:
        return {"header": [], "rows": []}
    head_line = lines[idx].rstrip("\r")
    delim = max(_DELIMS, key=lambda d: head_line.count(d))
    header = [h.strip() for h in _split(head_line, delim)]
    ncol = len(header)
    rows: list[dict[str, Any]] = []

    def problem(row: dict[str, Any], code: str, message: str, col: str | None = None) -> None:
        if code not in row["problems"]:
            row["problems"].append(code)
        loc = f"row {row['row']}" + (f", column {col}" if col else "")
        b.diag(code, loc, message, order=row["row"])

    for i in range(idx + 1, len(lines)):
        line = lines[i].rstrip("\r")
        if not line.strip():
            continue
        row = {"row": i + 1, "cells": [], "problems": []}
        rows.append(row)
        if line.count('"') % 2:
            cells = [c.strip() for c in line.replace('"', "").split(delim)]
            frag = next((c for c in line.split(delim) if c.count('"') % 2), line)
            problem(row, "csv.unbalanced_quote",
                    f"Unbalanced quote in {frag.strip()!r}; the row was split on delimiters instead of swallowing later rows.")
        else:
            cells = [c.strip() for c in _split(line, delim)]
        if len(cells) != ncol:
            for alt in _DELIMS:
                if alt != delim and line.count(alt) and len(_split(line, alt)) == ncol:
                    cells = [c.strip() for c in _split(line, alt)]
                    problem(row, "csv.delimiter_mixed", f"Row uses {alt!r} as delimiter instead of {delim!r}: {line!r}")
                    break
        if len(cells) != ncol:
            problem(row, "csv.column_count", f"Row has {len(cells)} cells but the header has {ncol}: {line!r}")
        row["cells"] = cells

    def is_total(r: dict[str, Any]) -> bool:
        return any(_TOTAL_LABEL.match(c) for c in r["cells"][:2] if c)

    data = [r for r in rows if not is_total(r)]
    totals = [r for r in rows if is_total(r)]

    def col(c: int, rs: list[dict[str, Any]] = data) -> list[tuple[dict[str, Any], str]]:
        return [(r, r["cells"][c]) for r in rs if c < len(r["cells"])]

    # dates and timestamps
    date_cols: dict[int, list[tuple[dict[str, Any], datetime]]] = {}
    for c in range(ncol):
        parsed = []
        for r, v in col(c):
            if v and _ISO_LIKE.match(v):
                dt = parse_iso(v)
                if dt is None:
                    problem(r, "date.impossible", f"{v!r} is not a real date or time.", header[c])
                else:
                    parsed.append((r, dt))
        if parsed:
            date_cols[c] = parsed

    # duplicate ids in an id-like first column whose values are otherwise unique
    if ncol and re.search(r"(^|_)(id|ref|reference|no|number|uuid)$|id$", header[0], re.I):
        vals = [(r, v) for r, v in col(0) if v]
        if vals and len({v for _, v in vals}) >= 0.8 * len(vals):
            seen: dict[str, int] = {}
            for r, v in vals:
                if v in seen:
                    problem(r, "csv.duplicate_id", f"Id {v!r} already used in row {seen[v]}.", header[0])
                else:
                    seen[v] = r["row"]

    for c in range(ncol):
        name = header[c]
        cells = col(c)
        filled = [(r, v) for r, v in cells if v != ""]
        empty = [r for r, v in cells if v == ""]
        # missing values in a column that is otherwise always populated
        if len(filled) >= 3 and empty and len(empty) <= max(1, len(cells) // 10):
            for r in empty:
                problem(r, "csv.missing_value", f"Empty {name!r} where every other row has a value.", name)
        nums = [(r, to_number(v)) for r, v in filled]
        nums = [(r, x) for r, x in nums if x is not None]
        is_numeric = len(nums) >= 3 and len(nums) >= 0.6 * len(filled) and c not in date_cols
        if is_numeric:
            words = set(re.split(r"[_\s\-]+", name.lower())) | ({"percent"} if "%" in name else set())
            if words & _NONNEG_WORDS:
                for r, x in nums:
                    if x < 0 and all(y >= 0 for r2, y in nums if r2 is not r):
                        problem(r, "csv.negative", f"Negative value {_fmt(x)} in {name!r}, which cannot be negative.", name)
            if len(nums) >= 5 and not (c == 0):
                xs = [x for _, x in nums]
                med = statistics.median(xs)
                mad = statistics.median([abs(x - med) for x in xs])
                if mad > 0:
                    for r, x in nums:
                        others = [y for r2, y in nums if r2 is not r]
                        same_sign = all(y >= 0 for y in others) or all(y <= 0 for y in others)
                        if same_sign and abs(x - med) > 10 * mad:
                            problem(r, "csv.outlier",
                                    f"Value {_fmt(x)} in {name!r} is far from the column's typical value {_fmt(med)}.", name)
        # unit / currency columns with a minority value
        if _UNIT_COL.search(name) and len(filled) >= 3:
            counts: dict[str, int] = {}
            for _, v in filled:
                counts[v] = counts.get(v, 0) + 1
            dominant = max(counts, key=lambda k: counts[k])
            if 1 < len(counts) <= 4 and counts[dominant] >= 0.6 * len(filled):
                for r, v in filled:
                    if v != dominant:
                        problem(r, "csv.unit_mixed", f"{name!r} is {v!r} here but {dominant!r} in most rows.", name)

    # timestamps going backwards in a mostly ordered column
    for c, parsed in date_cols.items():
        if not _TIME_COL.search(header[c]) or len(parsed) < 3:
            continue
        drops = [(parsed[k][0], parsed[k][1], parsed[k - 1][1]) for k in range(1, len(parsed)) if parsed[k][1] < parsed[k - 1][1]]
        if drops and len(drops) <= 0.25 * (len(parsed) - 1):
            for r, cur, prev in drops:
                problem(r, "time.non_monotonic",
                        f"{header[c]} {r['cells'][c]!r} is earlier than the previous row's value ({prev.isoformat()}).",
                        header[c])

    # stated totals
    for t in totals:
        for c in range(ncol):
            if c >= len(t["cells"]):
                continue
            stated = to_number(t["cells"][c])
            if stated is None:
                continue
            all_vals = [to_number(v) for _, v in col(c)]
            valid_vals = [to_number(v) for r, v in col(c) if not (set(r["problems"]) & _BLOCKING)]
            all_sum = sum(x for x in all_vals if x is not None)
            valid_sum = sum(x for x in valid_vals if x is not None)
            if abs(stated - valid_sum) > 0.005:
                b.diag("csv.total_mismatch", f"row {t['row']}, column {header[c]}",
                       f"Total row states {t['cells'][c]} for {header[c]!r}, but the valid data rows sum to "
                       f"{valid_sum:.2f} (all parsed rows: {all_sum:.2f}).", order=t["row"])
                t["problems"].append("csv.total_mismatch")

    return {"header": header, "delimiter": delim, "rows": rows}


# --------------------------------------------------------------------------------------------- JSON


def _scan_records(text: str) -> tuple[list[Any], str | None, bool]:
    """Recover complete objects inside the first array. Returns (records, array key, document_was_unterminated)."""
    depth = 0
    in_str = esc = False
    arr_depth: int | None = None
    obj_start: int | None = None
    records: list[Any] = []
    key: str | None = None
    for i, ch in enumerate(text):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in "[{":
            depth += 1
            if ch == "[" and arr_depth is None:
                arr_depth = depth
                m = re.search(r'"([^"\\]*)"\s*:\s*$', text[max(0, i - 200):i])
                key = m.group(1) if m else None
            elif ch == "{" and arr_depth is not None and depth == arr_depth + 1 and obj_start is None:
                obj_start = i
        elif ch in "]}":
            if ch == "}" and obj_start is not None and arr_depth is not None and depth == arr_depth + 1:
                try:
                    records.append(json.loads(text[obj_start:i + 1]))
                except ValueError:
                    pass
                obj_start = None
            if ch == "]" and arr_depth is not None and depth == arr_depth:
                arr_depth = -1  # first array closed; stop collecting
            depth -= 1
    return records, key, in_str or depth > 0


def _find_records(data: Any) -> tuple[list[Any], str | None]:
    if isinstance(data, list):
        return data, None
    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
                return v, k
    return [], None


def normalise_json(text: str, b: Builder, now: datetime) -> dict[str, Any]:
    try:
        data = json.loads(text)
        records, key = _find_records(data)
        structured: dict[str, Any] = {"complete": True, "records": records, "recovered": len(records)}
    except ValueError as exc:
        records, key, unterminated = _scan_records(text)
        code = "json.truncated" if unterminated else "json.invalid"
        what = "ends before the document is complete" if unterminated else "is not valid JSON"
        b.diag(code, f"character {getattr(exc, 'pos', '?')}",
               f"The JSON {what} ({exc.__class__.__name__}: {getattr(exc, 'msg', exc)}); recovered {len(records)} complete record(s).",
               severity="error", order=0)
        structured = {"complete": False, "records": records, "recovered": len(records)}
    if key:
        structured["records_path"] = key
    base = key or ""
    dicts = [(i, r) for i, r in enumerate(records) if isinstance(r, dict)]

    def loc(i: int, f: str) -> str:
        return f"{base}[{i}].{f}"

    fields: list[str] = []
    for _, r in dicts:
        for f in r:
            if f not in fields:
                fields.append(f)
    for f in fields:
        present = [(i, r[f]) for i, r in dicts if f in r]
        # duplicate ids
        if f.lower() in ("id", "uuid") or f.lower().endswith("_id"):
            seen: dict[Any, int] = {}
            for i, v in present:
                if isinstance(v, (str, int)) and not isinstance(v, bool):
                    if v in seen:
                        b.diag("json.duplicate_id", loc(i, f), f"Id {v!r} is already used by record {seen[v]}.", order=i + 1)
                    else:
                        seen[v] = i
        # numeric in most records, non-numeric string in some
        numeric = [i for i, v in present if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if len(numeric) >= 2 and len(numeric) > len(present) / 2:
            for i, v in present:
                if isinstance(v, str) and to_number(v) is None:
                    b.diag("type.mismatch", loc(i, f), f"{f!r} is numeric in other records but {v!r} here.", order=i + 1)
        # future years and dates
        for i, v in present:
            if f.lower() == "year" or f.lower().endswith("_year"):
                y = to_number(v)
                if y is not None and y > now.year:
                    b.diag("date.future", loc(i, f), f"Year {v!r} is later than the current year {now.year}.", order=i + 1)
            elif isinstance(v, str) and _ISO_LIKE.match(v.strip()):
                dt = parse_iso(v)
                if dt is None:
                    b.diag("date.impossible", loc(i, f), f"{v!r} is not a real date or time.", order=i + 1)
                elif dt > now:
                    b.diag("date.future", loc(i, f), f"{v!r} is later than now ({now.date().isoformat()}).", order=i + 1)
    return structured
