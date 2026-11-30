"""Deterministic, model-free parsing of personal record files into typed memory records.

Never raises on malformed input: every problem becomes a line in ``diagnostics``. The text of a journal entry is
the owner's own data and is stored as data; nothing in it is treated as an instruction.

Record ids are stable (a hash of the file name and the row / entry key), so ingesting the same file twice adds
nothing the second time.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, get_args

from pydantic import BaseModel, Field

from habitat.contracts.memory import MemoryRecord, RecordKind

MAX_CONTENT_CHARS = 2_000_000
MAX_STATEMENT_CHARS = 1500
JOURNAL_TYPES = ("journal", "dream", "reflection")
_KINDS = set(get_args(RecordKind))


class IngestResult(BaseModel):
    added: int = 0
    records: list[str] = Field(default_factory=list)   # ids of records added by this call
    skipped: int = 0                                    # rows / cells / entries rejected as invalid
    diagnostics: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class Metric:
    name: str
    domain: str
    unit: str
    label: str
    lo: float | None = None
    hi: float | None = None
    kind: str = "observation"
    text: bool = False        # free text (no numeric value)
    clock: bool = False       # HH:MM time of day


METRICS: dict[str, Metric] = {m.name: m for m in (
    Metric("sleep_hours", "sleep", "hours", "Sleep", 0.0, 16.0),
    Metric("sleep_score", "sleep", "score", "Sleep score", 0.0, 100.0),
    Metric("bedtime", "sleep", "clock_hours", "Bedtime", clock=True),
    Metric("wake_time", "sleep", "clock_hours", "Wake time", clock=True),
    Metric("resting_hr", "physiology", "bpm", "Resting heart rate", 25.0, 220.0),
    Metric("hrv_ms", "physiology", "ms", "Heart-rate variability", 1.0, 300.0),
    Metric("steps", "activity", "steps", "Steps", 0.0, 150_000.0),
    Metric("active_minutes", "activity", "minutes", "Active minutes", 0.0, 1440.0),
    Metric("workout", "activity", "text", "Workout", text=True),
    Metric("calories", "nutrition", "kcal", "Calories", 0.0, 15_000.0),
    Metric("protein_g", "nutrition", "g", "Protein", 0.0, 600.0),
    Metric("caffeine_mg", "nutrition", "mg", "Caffeine", 0.0, 3000.0),
    Metric("alcohol_units", "nutrition", "units", "Alcohol", 0.0, 60.0),
    Metric("meals", "nutrition", "text", "Meals", text=True),
    Metric("mood", "reflection", "rating_1_5", "Mood (own rating, 1-5)", 1.0, 5.0, kind="self_report"),
    Metric("energy", "reflection", "rating_1_5", "Energy (own rating, 1-5)", 1.0, 5.0, kind="self_report"),
)}

# Exclusive lower bound for these (a night of 0 hours is not a measurement we can believe).
_STRICT_LOWER = {"sleep_hours"}


@dataclass
class Parsed:
    records: list[MemoryRecord] = field(default_factory=list)
    skipped: int = 0
    diagnostics: list[str] = field(default_factory=list)


def record_id(filename: str, key: str) -> str:
    return "life_" + hashlib.sha256(f"{filename}\x1f{key}".encode("utf-8")).hexdigest()[:20]


def _day(d: date) -> datetime:
    return datetime.combine(d, time(0, 0), tzinfo=timezone.utc)


def parse_date(value: str) -> date | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        if len(value) == 10:
            return date.fromisoformat(value)
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    v = value.strip()
    try:
        if len(v) == 10:
            return _day(date.fromisoformat(v))
        dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _clock(value: str) -> float | None:
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", value.strip())
    if not m:
        return None
    h, mnt = int(m.group(1)), int(m.group(2))
    if h > 23 or mnt > 59:
        return None
    return round(h + mnt / 60, 2)


def _fmt(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:g}"


def _base(now: datetime, extra_tags: list[str]) -> dict[str, Any]:
    return {"valid_from": now, "created_at": now, "tags": list(extra_tags)}


# --------------------------------------------------------------------------------------------------- CSV

def parse_csv(filename: str, content: str, *, now: datetime, extra_tags: list[str]) -> Parsed:
    out = Parsed()
    try:
        rows = list(csv.reader(io.StringIO(content)))
    except csv.Error as exc:
        out.diagnostics.append(f"{filename}: not readable as CSV ({exc})")
        return out
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        out.diagnostics.append(f"{filename}: empty file")
        return out
    header = [h.strip().lower() for h in rows[0]]
    if "date" not in header:
        out.diagnostics.append(f"{filename}: header has no 'date' column; nothing ingested")
        return out
    date_col = header.index("date")
    columns: list[tuple[int, Metric]] = []
    for i, name in enumerate(header):
        if i == date_col:
            continue
        if name in METRICS:
            columns.append((i, METRICS[name]))
        else:
            out.diagnostics.append(f"{filename}: unknown column {name!r} ignored")
    latest_allowed = (now + timedelta(days=1)).date()
    for line_no, row in enumerate(rows[1:], start=2):
        raw_date = row[date_col] if date_col < len(row) else ""
        d = parse_date(raw_date)
        if d is None:
            out.skipped += 1
            out.diagnostics.append(f"{filename} line {line_no}: unreadable date {raw_date!r}; row skipped")
            continue
        if d > latest_allowed:
            out.skipped += 1
            out.diagnostics.append(f"{filename} line {line_no}: date {d} is in the future; row skipped")
            continue
        for i, metric in columns:
            cell = row[i].strip() if i < len(row) else ""
            if not cell:
                continue
            rec = _metric_record(filename, d, metric, cell, now=now, extra_tags=extra_tags)
            if isinstance(rec, str):
                out.skipped += 1
                out.diagnostics.append(f"{filename} line {line_no}: {rec}")
            else:
                out.records.append(rec)
    return out


def _metric_record(
    filename: str, d: date, metric: Metric, cell: str, *, now: datetime, extra_tags: list[str]
) -> MemoryRecord | str:
    iso = d.isoformat()
    tags = [f"metric:{metric.name}", f"unit:{metric.unit}", f"date:{iso}"]
    if metric.text:
        text = cell[:300]
        statement = f"{metric.label} on {iso}: {text}"
    elif metric.clock:
        value = _clock(cell)
        if value is None:
            return f"{metric.name} value {cell!r} is not a HH:MM time; skipped"
        if metric.name == "bedtime" and value < 12:
            value = round(value + 24, 2)   # after midnight: keep bedtimes on one increasing scale
        tags.insert(0, f"value:{_fmt(value)}")
        statement = f"{metric.label} on {iso}: {cell}."
    else:
        try:
            value = float(cell)
        except ValueError:
            return f"{metric.name} value {cell!r} is not a number; skipped"
        if value != value or value in (float("inf"), float("-inf")):
            return f"{metric.name} value {cell!r} is not a number; skipped"
        too_low = metric.lo is not None and (value <= metric.lo if metric.name in _STRICT_LOWER else value < metric.lo)
        if too_low or (metric.hi is not None and value > metric.hi):
            return f"{metric.name} value {cell!r} is outside the plausible range; skipped"
        tags.insert(0, f"value:{_fmt(value)}")
        statement = f"{metric.label} on {iso}: {_fmt(value)} {metric.unit}."
        if metric.kind == "self_report":
            statement = f"{metric.label} on {iso}: {_fmt(value)} (self-rated, not a measurement)."
    base = _base(now, extra_tags)
    return MemoryRecord(
        id=record_id(filename, f"csv|{iso}|{metric.name}"),
        kind=metric.kind,  # type: ignore[arg-type]
        domain=metric.domain,
        occurred_at=_day(d),
        subject=f"{metric.name}:{iso}",
        statement=statement,
        source=filename,
        tags=tags + base.pop("tags"),
        **base,
    )


# --------------------------------------------------------------------------------------------------- Markdown

_HEADING = re.compile(r"^##\s+(\d{4}-\d{2}-\d{2})\b(.*)$")
_FM_LINE = re.compile(r"^([A-Za-z_][\w-]*)\s*:\s*(.*)$")
_DATE_IN_NAME = re.compile(r"(\d{4}-\d{2}-\d{2})")


@dataclass
class _Entry:
    meta: dict[str, str]
    lines: list[str] = field(default_factory=list)


def _split_entries(content: str) -> list[_Entry]:
    lines = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    entries: list[_Entry] = []
    current: _Entry | None = None
    file_type: str | None = None
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.strip() == "---":
            j = i + 1
            meta: dict[str, str] = {}
            while j < len(lines) and _FM_LINE.match(lines[j].strip()) and lines[j].strip() != "---":
                m = _FM_LINE.match(lines[j].strip())
                assert m is not None
                meta[m.group(1).lower()] = m.group(2).strip().strip("'\"")
                j += 1
            if meta and j < len(lines) and lines[j].strip() == "---":
                file_type = meta.get("type")   # headings below this block inherit its type
                current = _Entry(meta=meta)
                entries.append(current)
                i = j + 1
                continue
            i += 1   # a bare separator
            continue
        h = _HEADING.match(line.strip())
        if h:
            rest = h.group(2).lower()
            kind = next((t for t in JOURNAL_TYPES if t in rest), None)
            inherited = file_type
            meta = {"date": h.group(1)}
            if kind or inherited:
                meta["type"] = kind or inherited  # type: ignore[assignment]
            # A heading directly after a frontmatter block with no text of its own belongs to that block.
            if current is not None and not "".join(current.lines).strip() and "date" not in current.meta:
                current.meta.update(meta)
            else:
                current = _Entry(meta=meta)
                entries.append(current)
            i += 1
            continue
        if current is None:
            current = _Entry(meta={})
            entries.append(current)
        current.lines.append(line)
        i += 1
    return entries


def _chunks(text: str, limit: int = MAX_STATEMENT_CHARS) -> list[str]:
    if len(text) <= limit:
        return [text]
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    pieces: list[str] = []
    for p in paragraphs:
        while len(p) > limit:
            cut = p.rfind(" ", 0, limit)
            cut = cut if cut > limit // 2 else limit
            pieces.append(p[:cut].strip())
            p = p[cut:].strip()
        if p:
            pieces.append(p)
    chunks: list[str] = []
    for piece in pieces:
        if chunks and len(chunks[-1]) + 2 + len(piece) <= limit:
            chunks[-1] = chunks[-1] + "\n\n" + piece
        else:
            chunks.append(piece)
    return chunks


def parse_markdown(filename: str, content: str, *, now: datetime, extra_tags: list[str]) -> Parsed:
    out = Parsed()
    name_date = _DATE_IN_NAME.search(filename)
    latest_allowed = (now + timedelta(days=1)).date()
    for n, entry in enumerate(_split_entries(content), start=1):
        text = "\n".join(entry.lines).strip()
        if not text:
            continue
        raw_date = entry.meta.get("date") or (name_date.group(1) if name_date else "")
        d = parse_date(raw_date)
        if d is None:
            out.skipped += 1
            out.diagnostics.append(f"{filename} entry {n}: no readable date ({raw_date!r}); entry skipped")
            continue
        if d > latest_allowed:
            out.skipped += 1
            out.diagnostics.append(f"{filename} entry {n}: date {d} is in the future; entry skipped")
            continue
        etype = (entry.meta.get("type") or "journal").strip().lower()
        if etype not in JOURNAL_TYPES:
            out.diagnostics.append(f"{filename} entry {n}: unknown type {etype!r}; treated as journal")
            etype = "journal"
        iso = d.isoformat()
        chunks = _chunks(text)
        for c, chunk in enumerate(chunks, start=1):
            tags = [etype, f"date:{iso}", *extra_tags]
            if len(chunks) > 1:
                tags.append(f"part:{c}/{len(chunks)}")
            out.records.append(MemoryRecord(
                id=record_id(filename, f"md|{n}|{iso}|{etype}|{c}"),
                kind="self_report",
                domain=etype,
                occurred_at=_day(d),
                subject=f"{etype}:{iso}",
                statement=chunk,
                source=filename,
                tags=tags,
                valid_from=now,
                created_at=now,
            ))
    if not out.records and not out.diagnostics:
        out.diagnostics.append(f"{filename}: no entries found")
    return out


# --------------------------------------------------------------------------------------------------- JSON

def parse_json(filename: str, content: str, *, now: datetime, extra_tags: list[str]) -> Parsed:
    out = Parsed()
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        out.diagnostics.append(f"{filename}: not valid JSON ({exc.msg} at line {exc.lineno})")
        return out
    if isinstance(data, dict) and isinstance(data.get("records"), list):
        data = data["records"]
    if not isinstance(data, list):
        out.diagnostics.append(f"{filename}: expected a list of record objects")
        return out
    for n, item in enumerate(data, start=1):
        problem = None
        if not isinstance(item, dict):
            problem = "not an object"
        else:
            kind = item.get("kind")
            subject, statement = item.get("subject"), item.get("statement")
            if kind not in _KINDS:
                problem = f"unknown kind {kind!r}"
            elif not isinstance(subject, str) or not subject.strip():
                problem = "missing subject"
            elif not isinstance(statement, str) or not statement.strip():
                problem = "missing statement"
        if problem is None:
            assert isinstance(item, dict)
            occurred = parse_datetime(item.get("occurred_at"))
            if item.get("occurred_at") not in (None, "") and occurred is None:
                problem = f"unreadable occurred_at {item.get('occurred_at')!r}"
            conf = item.get("confidence")
            if problem is None and conf is not None:
                if isinstance(conf, bool) or not isinstance(conf, (int, float)) or not 0 <= conf <= 1:
                    problem = "confidence must be a number between 0 and 1"
            tags = item.get("tags", [])
            if problem is None and (not isinstance(tags, list) or not all(isinstance(t, str) for t in tags)):
                problem = "tags must be a list of strings"
            domain = item.get("domain", "general")
            if problem is None and (not isinstance(domain, str) or not domain.strip()):
                problem = "domain must be a non-empty string"
            status = item.get("status", "active")
            if problem is None and status not in ("active", "proposed"):
                problem = "status may only be 'active' or 'proposed'"
        if problem is not None:
            out.skipped += 1
            out.diagnostics.append(f"{filename} item {n}: {problem}; skipped")
            continue
        source = item.get("source") if isinstance(item.get("source"), str) and item.get("source") else filename
        statement = item["statement"].strip()[:MAX_STATEMENT_CHARS * 2]
        key_hash = hashlib.sha256(statement.encode("utf-8")).hexdigest()[:12]
        out.records.append(MemoryRecord(
            id=record_id(filename, f"json|{item['kind']}|{item['subject']}|{_iso_or(occurred)}|{key_hash}"),
            kind=item["kind"],
            domain=domain.strip().lower(),
            occurred_at=occurred,
            subject=item["subject"].strip()[:200],
            statement=statement,
            source=source,
            confidence=float(conf) if conf is not None else None,
            status=status,
            tags=[*tags, *extra_tags],
            valid_from=now,
            created_at=now,
        ))
    return out


def _iso_or(dt: datetime | None) -> str:
    return dt.isoformat() if dt is not None else ""


def parse_file(filename: str, content: str, *, now: datetime, extra_tags: list[str] | None = None) -> Parsed:
    """Dispatch by extension. Never raises for bad input."""
    extra = list(extra_tags or [])
    name = (filename or "").strip()
    if not name:
        return Parsed(diagnostics=["a file name is required"])
    if not isinstance(content, str):
        return Parsed(diagnostics=[f"{name}: content must be text"])
    if len(content) > MAX_CONTENT_CHARS:
        return Parsed(diagnostics=[f"{name}: larger than {MAX_CONTENT_CHARS} characters; not ingested"])
    content = content.lstrip("﻿")
    lower = name.lower()
    try:
        if lower.endswith(".csv"):
            return parse_csv(name, content, now=now, extra_tags=extra)
        if lower.endswith((".md", ".markdown", ".txt")):
            return parse_markdown(name, content, now=now, extra_tags=extra)
        if lower.endswith(".json"):
            return parse_json(name, content, now=now, extra_tags=extra)
    except Exception as exc:  # defensive: malformed input must never crash ingestion
        return Parsed(diagnostics=[f"{name}: could not be parsed ({type(exc).__name__})"])
    return Parsed(diagnostics=[f"{name}: unsupported file type (expected .csv, .md or .json)"])
