"""SQLite-backed ``MemoryService``. Deterministic: no embeddings, no model calls.

Orientation ranks ``active`` records by keyword overlap between the record (subject, statement, tags) and the
mission context: the objective, ``mission.context["query_text"]`` (the owner's latest message on a conversation
turn), the observation source name and the first ~4000 chars of its visible text. Up to three ``self_report``
records tagged ``standing`` are always served: they are the owner's standing preferences. Ties are broken by
recency of ``occurred_at`` (newest first). At most ``MAX_OBSERVATIONS_PER_DOMAIN`` observation records (or other
time-series rows, tagged ``metric:<name>``) per domain are served, so hundreds of nightly measurements cannot crowd out everything else; an inhabitant can ask for
more through the life organ's tools.

Schema migration: a database created before ``domain`` / ``occurred_at`` existed gains the columns on open.
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any, Callable, Sequence

from habitat.contracts.common import HabitatError, NotFound, new_id, utcnow
from habitat.contracts.events import K, Ledger
from habitat.contracts.memory import MemoryRecord, RecordKind, RecordStatus
from habitat.contracts.missions import Mission
from habitat.contracts.perception import Observation
from habitat.store import Database

_DDL = """
CREATE TABLE IF NOT EXISTS memory_records (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    subject TEXT NOT NULL,
    statement TEXT NOT NULL,
    source TEXT NOT NULL,
    evidence_refs TEXT NOT NULL,
    confidence REAL,
    status TEXT NOT NULL,
    tags TEXT NOT NULL,
    valid_from TEXT NOT NULL,
    valid_to TEXT,
    superseded_by TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS memory_status_kind ON memory_records(status, kind);
CREATE INDEX IF NOT EXISTS memory_subject ON memory_records(subject);
"""

# Columns added after the first schema; each is added with ALTER TABLE when an older database lacks it.
_MIGRATIONS = (
    ("domain", "ALTER TABLE memory_records ADD COLUMN domain TEXT NOT NULL DEFAULT 'general'"),
    ("occurred_at", "ALTER TABLE memory_records ADD COLUMN occurred_at TEXT"),
)
_POST_MIGRATION_DDL = "CREATE INDEX IF NOT EXISTS memory_domain ON memory_records(domain, status);"

VISIBLE_TEXT_WINDOW = 4000
STANDING_TAG = "standing"
MAX_STANDING = 3
MAX_OBSERVATIONS_PER_DOMAIN = 2

STOPWORDS = frozenset(
    """
    about above after again against also been before being below between both could does doing down during each
    from further have having here hers herself himself into itself just more most myself only other ours ourselves
    over same should some such than that their theirs them themselves then there these they this those through
    under until very were what when where which while whom will with would your yours yourself yourselves
    shall must might into upon onto within without because each every many much http https www html
    """.split()
)

_WORD = re.compile(r"[a-z0-9]+")


def tokenise(text: str) -> set[str]:
    """Lowercase words of at least four characters, minus stopwords."""
    return {w for w in _WORD.findall(text.lower()) if len(w) >= 4 and w not in STOPWORDS}


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt is not None else None


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def effective_time(r: MemoryRecord) -> datetime:
    """When the thing happened: ``occurred_at``, falling back to ``valid_from``. Always timezone-aware."""
    return _aware(r.occurred_at if r.occurred_at is not None else r.valid_from)


def _row_to_record(row: Any) -> MemoryRecord:
    return MemoryRecord(
        id=row["id"],
        kind=row["kind"],
        domain=row["domain"] or "general",
        occurred_at=datetime.fromisoformat(row["occurred_at"]) if row["occurred_at"] else None,
        subject=row["subject"],
        statement=row["statement"],
        source=row["source"],
        evidence_refs=json.loads(row["evidence_refs"]),
        confidence=row["confidence"],
        status=row["status"],
        tags=json.loads(row["tags"]),
        valid_from=datetime.fromisoformat(row["valid_from"]),
        valid_to=datetime.fromisoformat(row["valid_to"]) if row["valid_to"] else None,
        superseded_by=row["superseded_by"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def _record_tokens(r: MemoryRecord) -> set[str]:
    return tokenise(" ".join([r.subject, r.statement, *r.tags]))


def _haystack(r: MemoryRecord) -> str:
    return " ".join([r.subject, r.statement, *r.tags]).lower()


def _is_series_row(r: MemoryRecord) -> bool:
    """Observations, and any record that is one row of a time series (tagged ``metric:<name>``, e.g. a daily
    self-rated mood), are capped per domain in an orientation."""
    return r.kind == "observation" or any(t.startswith("metric:") for t in r.tags)


def _actor_for(source: str) -> str:
    if source == "owner":
        return "owner"
    if source.startswith("inhabitant:"):
        return source
    return "habitat"


class SqliteMemoryService:
    def __init__(self, db: Database, ledger: Ledger, *, now: Callable[[], datetime] = utcnow):
        self._db = db
        self._ledger = ledger
        self._now = now
        self._db.script(_DDL)
        self._migrate()

    def _migrate(self) -> None:
        with self._db.transaction() as db:
            present = {row["name"] for row in db.query("PRAGMA table_info(memory_records)")}
            for column, ddl in _MIGRATIONS:
                if column not in present:
                    db.execute(ddl)
        self._db.script(_POST_MIGRATION_DDL)

    def _insert(self, r: MemoryRecord) -> None:
        try:
            self._db.execute(
                "INSERT INTO memory_records(id, kind, domain, occurred_at, subject, statement, source, evidence_refs,"
                " confidence, status, tags, valid_from, valid_to, superseded_by, created_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    r.id, r.kind, r.domain or "general", _iso(r.occurred_at), r.subject, r.statement, r.source,
                    json.dumps(r.evidence_refs, ensure_ascii=False), r.confidence, r.status,
                    json.dumps(r.tags, ensure_ascii=False), _iso(r.valid_from), _iso(r.valid_to),
                    r.superseded_by, _iso(r.created_at),
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise HabitatError(f"memory record {r.id} already exists") from exc

    def add(self, record: MemoryRecord) -> MemoryRecord:
        with self._db.transaction():
            self._insert(record)
            self._ledger.append(
                K.MEMORY_ADDED,
                actor=_actor_for(record.source),
                data={"record_id": record.id, "kind": record.kind, "domain": record.domain,
                      "source": record.source},
            )
        return record

    def get(self, record_id: str) -> MemoryRecord:
        row = self._db.one("SELECT * FROM memory_records WHERE id = ?", (record_id,))
        if row is None:
            raise NotFound(f"unknown memory record: {record_id}")
        return _row_to_record(row)

    def _select(
        self,
        *,
        kinds: Sequence[str] | None,
        subject_prefix: str | None,
        status: Sequence[str],
        domains: Sequence[str] | None = None,
    ) -> list[MemoryRecord]:
        sql = "SELECT * FROM memory_records WHERE 1=1"
        params: list[Any] = []
        status = list(status)
        if not status:
            return []
        sql += f" AND status IN ({','.join('?' * len(status))})"
        params.extend(status)
        if kinds is not None:
            kinds = list(kinds)
            if not kinds:
                return []
            sql += f" AND kind IN ({','.join('?' * len(kinds))})"
            params.extend(kinds)
        if subject_prefix is not None:
            sql += " AND substr(subject, 1, ?) = ?"
            params.extend([len(subject_prefix), subject_prefix])
        if domains is not None:
            domains = list(domains)
            if not domains:
                return []
            sql += f" AND domain IN ({','.join('?' * len(domains))})"
            params.extend(domains)
        sql += " ORDER BY created_at, id"
        return [_row_to_record(r) for r in self._db.query(sql, params)]

    def query(
        self,
        *,
        kinds: Sequence[RecordKind] | None = None,
        subject_prefix: str | None = None,
        text: str | None = None,
        status: Sequence[RecordStatus] = ("active",),
        limit: int = 50,
        domains: Sequence[str] | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[MemoryRecord]:
        """``text``: every whitespace-separated keyword must appear (case-insensitive substring) in the record's
        subject, statement or tags. ``since`` / ``until`` (inclusive) filter on ``occurred_at``, falling back to
        ``valid_from``. Newest first when a time or domain filter is given, otherwise oldest first."""
        records = self._select(kinds=kinds, subject_prefix=subject_prefix, status=status, domains=domains)
        if text:
            words = [w for w in text.lower().split() if w]
            records = [r for r in records if all(w in _haystack(r) for w in words)]
        if since is not None:
            lo = _aware(since)
            records = [r for r in records if effective_time(r) >= lo]
        if until is not None:
            hi = _aware(until)
            records = [r for r in records if effective_time(r) <= hi]
        if domains is not None or since is not None or until is not None:
            records.sort(key=lambda r: (effective_time(r), _aware(r.created_at), r.id), reverse=True)
        return records[: max(0, limit)]

    def domains(self) -> list[dict[str, Any]]:
        """``[{domain, count, proposed, latest}]`` over non-retracted records, sorted by domain name. ``count``
        includes superseded and proposed records; ``proposed`` counts those awaiting the owner; ``latest`` is the
        newest ``occurred_at`` (falling back to ``valid_from``), ISO 8601."""
        records = self._select(kinds=None, subject_prefix=None, status=("active", "proposed", "superseded"))
        out: dict[str, dict[str, Any]] = {}
        for r in records:
            entry = out.setdefault(r.domain, {"domain": r.domain, "count": 0, "proposed": 0, "latest": None})
            entry["count"] += 1
            if r.status == "proposed":
                entry["proposed"] += 1
            t = effective_time(r)
            if entry["latest"] is None or t > entry["latest"]:
                entry["latest"] = t
        result = []
        for name in sorted(out):
            entry = out[name]
            entry["latest"] = entry["latest"].isoformat() if entry["latest"] is not None else None
            result.append(entry)
        return result

    def orientation(
        self, mission: Mission, observation: Observation | None, *, session_id: str, limit: int = 12
    ) -> list[MemoryRecord]:
        context = [mission.objective]
        query_text = mission.context.get("query_text", "") if isinstance(mission.context, dict) else ""
        if isinstance(query_text, str) and query_text:
            context.append(query_text[:VISIBLE_TEXT_WINDOW])
        if observation is not None:
            context.append(observation.source_name)
            context.append(observation.visible_text[:VISIBLE_TEXT_WINDOW])
        wanted = tokenise(" ".join(context))
        records = self._select(kinds=None, subject_prefix=None, status=("active",))
        scored = [(len(wanted & _record_tokens(r)), r) for r in records]

        def rank(item: tuple[int, MemoryRecord]) -> tuple:
            score, r = item
            dated = r.occurred_at is not None
            recency = -_aware(r.occurred_at).timestamp() if dated else 0.0  # type: ignore[arg-type]
            return (-score, 0 if r.kind == "self_report" else 1, 0 if dated else 1, recency, r.created_at, r.id)

        scored.sort(key=rank)
        limit = max(0, limit)
        standing = [
            item for item in scored if item[1].kind == "self_report" and STANDING_TAG in item[1].tags
        ][: min(MAX_STANDING, limit)]
        chosen_ids = {r.id for _, r in standing}
        chosen = list(standing)
        per_domain: dict[str, int] = {}
        for score, r in scored:
            if len(chosen) >= limit:
                break
            if score > 0 and r.id not in chosen_ids:
                if _is_series_row(r):
                    if per_domain.get(r.domain, 0) >= MAX_OBSERVATIONS_PER_DOMAIN:
                        continue
                    per_domain[r.domain] = per_domain.get(r.domain, 0) + 1
                chosen.append((score, r))
                chosen_ids.add(r.id)
        chosen.sort(key=rank)
        served = [r for _, r in chosen]
        self._ledger.append(
            K.MEMORY_SERVED,
            mission_id=mission.id,
            session_id=session_id,
            data={"record_ids": [r.id for r in served]},
        )
        return served

    def propose(
        self,
        *,
        mission_id: str,
        session_id: str,
        subject: str,
        statement: str,
        evidence_refs: list[str],
        confidence: float | None = None,
    ) -> MemoryRecord:
        now = self._now()
        record = MemoryRecord(
            id=new_id("mem"),
            kind="interpretation",
            subject=subject,
            statement=statement,
            source=f"inhabitant:{session_id}",
            evidence_refs=list(evidence_refs),
            confidence=confidence,
            status="proposed",
            tags=[f"mission:{mission_id}"],
            valid_from=now,
            created_at=now,
        )
        with self._db.transaction():
            self._insert(record)
            self._ledger.append(
                K.MEMORY_PROPOSED,
                mission_id=mission_id,
                session_id=session_id,
                actor=f"inhabitant:{session_id}",
                data={"record_id": record.id, "statement": statement, "evidence_refs": record.evidence_refs},
            )
        return record

    def revise(self, record_id: str, *, status: RecordStatus, superseded_by: str | None = None) -> MemoryRecord:
        if status not in ("active", "proposed", "superseded", "retracted"):
            raise ValueError(f"unknown status: {status}")
        with self._db.transaction() as db:
            record = self.get(record_id)
            if superseded_by is not None:
                self.get(superseded_by)  # must exist
            valid_to = record.valid_to
            if status in ("superseded", "retracted") and valid_to is None:
                valid_to = self._now()
            elif status == "active":
                valid_to = None
            db.execute(
                "UPDATE memory_records SET status = ?, superseded_by = ?, valid_to = ? WHERE id = ?",
                (status, superseded_by if superseded_by is not None else record.superseded_by, _iso(valid_to),
                 record_id),
            )
            self._ledger.append(K.MEMORY_REVISED, actor="owner", data={"record_id": record_id, "status": status})
            return self.get(record_id)


def create_memory(db: Database, ledger: Ledger, *, now: Callable[[], datetime] = utcnow) -> SqliteMemoryService:
    return SqliteMemoryService(db, ledger, now=now)
