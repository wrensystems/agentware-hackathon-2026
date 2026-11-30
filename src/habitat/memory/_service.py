"""SQLite-backed ``MemoryService``. Deterministic: no embeddings, no model calls.

Orientation ranks ``active`` records by keyword overlap between the record (subject, statement, tags) and the
mission context (objective, observation source name, first ~4000 chars of visible text). Up to three
``self_report`` records tagged ``standing`` are always served: they are the owner's standing preferences.
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime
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

VISIBLE_TEXT_WINDOW = 4000
STANDING_TAG = "standing"
MAX_STANDING = 3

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


def _row_to_record(row: Any) -> MemoryRecord:
    return MemoryRecord(
        id=row["id"],
        kind=row["kind"],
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


class SqliteMemoryService:
    def __init__(self, db: Database, ledger: Ledger, *, now: Callable[[], datetime] = utcnow):
        self._db = db
        self._ledger = ledger
        self._now = now
        self._db.script(_DDL)

    def _insert(self, r: MemoryRecord) -> None:
        try:
            self._db.execute(
                "INSERT INTO memory_records(id, kind, subject, statement, source, evidence_refs, confidence, status,"
                " tags, valid_from, valid_to, superseded_by, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    r.id, r.kind, r.subject, r.statement, r.source,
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
        return record

    def get(self, record_id: str) -> MemoryRecord:
        row = self._db.one("SELECT * FROM memory_records WHERE id = ?", (record_id,))
        if row is None:
            raise NotFound(f"unknown memory record: {record_id}")
        return _row_to_record(row)

    def _select(
        self, *, kinds: Sequence[str] | None, subject_prefix: str | None, status: Sequence[str]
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
    ) -> list[MemoryRecord]:
        """``text``: every whitespace-separated keyword must appear (case-insensitive substring) in the record's
        subject, statement or tags."""
        records = self._select(kinds=kinds, subject_prefix=subject_prefix, status=status)
        if text:
            words = [w for w in text.lower().split() if w]
            records = [r for r in records if all(w in _haystack(r) for w in words)]
        return records[: max(0, limit)]

    def orientation(
        self, mission: Mission, observation: Observation | None, *, session_id: str, limit: int = 12
    ) -> list[MemoryRecord]:
        context = [mission.objective]
        if observation is not None:
            context.append(observation.source_name)
            context.append(observation.visible_text[:VISIBLE_TEXT_WINDOW])
        wanted = tokenise(" ".join(context))
        records = self._select(kinds=None, subject_prefix=None, status=("active",))
        scored = [(len(wanted & _record_tokens(r)), r) for r in records]

        def rank(item: tuple[int, MemoryRecord]) -> tuple:
            score, r = item
            return (-score, 0 if r.kind == "self_report" else 1, r.created_at, r.id)

        scored.sort(key=rank)
        limit = max(0, limit)
        standing = [
            item for item in scored if item[1].kind == "self_report" and STANDING_TAG in item[1].tags
        ][: min(MAX_STANDING, limit)]
        chosen_ids = {r.id for _, r in standing}
        chosen = list(standing)
        for score, r in scored:
            if len(chosen) >= limit:
                break
            if score > 0 and r.id not in chosen_ids:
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
            return self.get(record_id)


def create_memory(db: Database, ledger: Ledger, *, now: Callable[[], datetime] = utcnow) -> SqliteMemoryService:
    return SqliteMemoryService(db, ledger, now=now)
