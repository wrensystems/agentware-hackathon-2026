"""Storage and validation shared by the ``relate`` capability, the graph and the owner API."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Callable

from habitat.contracts.common import NotFound, new_id, utcnow
from habitat.contracts.memory import MemoryRecord, MemoryService
from habitat.store import Database

RELATIONS = ("co_occurs", "precedes", "echoes", "contrasts", "revises", "supports", "may_explain")
# Relationships that were not made with ``relate`` (e.g. interpretations seeded with a profile) are shown as this.
DEFAULT_RELATION = "interprets"
MIN_RECORDS, MAX_RECORDS = 2, 8
MAX_TEXT = 400
MAX_INHABITANT_CONFIDENCE = 0.9
MAX_PER_MISSION = 3
FALLBACK_DOMAIN = "reflection"

# Wording that asserts causation as fact. Only ``may_explain`` suggests a direction, and even then the stored
# record is a proposed interpretation; every other relation is refused if its statement claims a cause.
_CAUSAL = re.compile(r"\b(causes?|caused|causing|is the reason|are the reason|results? in|leads? to|led to)\b",
                     re.IGNORECASE)

_DDL = """
CREATE TABLE IF NOT EXISTS insight_relationships (
    record_id TEXT PRIMARY KEY,
    relation TEXT NOT NULL,
    significance TEXT NOT NULL DEFAULT '',
    mission_id TEXT,
    idempotency_key TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS insight_relationships_mission ON insight_relationships(mission_id);
"""


def shape_error(args: dict[str, Any], *, owner: bool = False) -> str | None:
    """A plain-language reason the arguments are malformed, or None. Pure."""
    records = args.get("records") if not owner else args.get("evidence")
    label = "evidence" if owner else "records"
    if not isinstance(records, list) or not all(isinstance(r, str) and r.strip() for r in records):
        return f"{label} must be a list of record ids"
    distinct = list(dict.fromkeys(r.strip() for r in records))
    lo = 1 if owner else MIN_RECORDS
    if not lo <= len(distinct) <= MAX_RECORDS:
        return f"{label} must name between {lo} and {MAX_RECORDS} distinct records"
    relation = args.get("relation")
    if relation not in RELATIONS:
        return f"relation must be one of: {', '.join(RELATIONS)}"
    statement = args.get("statement")
    if not isinstance(statement, str) or not statement.strip():
        return "statement is required"
    if len(statement) > MAX_TEXT:
        return f"statement must be at most {MAX_TEXT} characters"
    significance = args.get("significance", "")
    if significance is None:
        significance = ""
    if not isinstance(significance, str):
        return "significance must be text"
    if len(significance) > MAX_TEXT:
        return f"significance must be at most {MAX_TEXT} characters"
    if not owner:
        if not significance.strip():
            return "significance is required"
        confidence = args.get("confidence")
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
            return "confidence must be a number between 0 and 1"
        if relation != "may_explain" and _CAUSAL.search(statement):
            return ("the statement asserts a cause; a relationship records a connection, not causation "
                    "(use relation may_explain and phrase it as a possibility)")
    return None


class RelationshipStore:
    def __init__(self, db: Database, memory: MemoryService, now: Callable[[], datetime] = utcnow):
        self.db = db
        self.memory = memory
        self.now = now
        db.script(_DDL)

    def count_for_mission(self, mission_id: str) -> int:
        row = self.db.one("SELECT COUNT(*) AS n FROM insight_relationships WHERE mission_id = ?", (mission_id,))
        return int(row["n"]) if row else 0

    def by_key(self, idempotency_key: str) -> str | None:
        row = self.db.one("SELECT record_id FROM insight_relationships WHERE idempotency_key = ?",
                          (idempotency_key,))
        return str(row["record_id"]) if row else None

    def meta(self, record_id: str) -> dict[str, str] | None:
        row = self.db.one("SELECT relation, significance FROM insight_relationships WHERE record_id = ?", (record_id,))
        return {"relation": row["relation"], "significance": row["significance"]} if row else None

    def resolve(self, ids: list[str], granted: list[str] | None = None) -> list[MemoryRecord]:
        """Every id must name a stored, non-retracted record (inside ``granted`` domains when given)."""
        out = []
        for rid in ids:
            try:
                record = self.memory.get(rid)
            except NotFound:
                raise ValueError(f"unknown record: {rid}") from None
            if record.status == "retracted":
                raise ValueError(f"record {rid} has been retracted")
            if granted is not None and record.domain not in granted:
                raise ValueError(f"this mission may not read the owner's records in: {record.domain}")
            out.append(record)
        return out

    def store(self, *, evidence: list[MemoryRecord], relation: str, statement: str, significance: str,
              source: str, status: str, confidence: float | None, mission_id: str | None = None,
              idempotency_key: str | None = None) -> MemoryRecord:
        domains = {r.domain for r in evidence}
        domain = domains.pop() if len(domains) == 1 else FALLBACK_DOMAIN
        now = self.now()
        tags = ["relationship", f"relation:{relation}", "hypothesis"]
        if mission_id:
            tags.append(f"mission:{mission_id}")
        record = MemoryRecord(
            id=new_id("mem"), kind="interpretation", domain=domain, occurred_at=now,
            subject=f"relationship:{relation}", statement=statement.strip(), source=source,
            evidence_refs=[r.id for r in evidence], confidence=confidence, status=status,  # type: ignore[arg-type]
            tags=tags, valid_from=now, created_at=now,
        )
        with self.db.transaction():
            self.memory.add(record)
            self.db.execute(
                "INSERT INTO insight_relationships(record_id, relation, significance, mission_id, idempotency_key,"
                " created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (record.id, relation, significance.strip(), mission_id, idempotency_key, now.isoformat()),
            )
        return record
