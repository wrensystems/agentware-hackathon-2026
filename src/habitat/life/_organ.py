"""The life organ: the owner's personal records as a governed, queryable part of the habitat."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable

from habitat.contracts.capabilities import Capability
from habitat.contracts.common import HabitatError, NotFound, new_id, utcnow
from habitat.contracts.events import K, Ledger
from habitat.contracts.memory import MemoryRecord, MemoryService
from habitat.store import Database

from ._analysis import compute_signals
from ._capabilities import brief, build_life_capabilities
from ._ingest import IngestResult, parse_file
from ._seed import seed_life

_EPOCH = datetime(1900, 1, 1, tzinfo=timezone.utc)
_OWNER_KINDS = ("self_report", "observation", "outcome")


def _text(args: dict[str, Any], key: str, *, limit: int) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} is required")
    if len(value) > limit:
        raise ValueError(f"{key} is longer than {limit} characters")
    return value.strip()


class LifeOrgan:
    name = "life"
    title = "Personal understanding"
    description = (
        "The owner's personal records - sleep, activity, nutrition, physiology, journal, dreams, reflections, "
        "relationships, aspirations, priorities and beliefs - as typed, attributed records with dates. The records "
        "are real records in the habitat; the seeded person, Odile Pemberthy, is fictional and her data synthetic."
    )
    simulated = False

    def __init__(self, db: Database, ledger: Ledger, memory: MemoryService, *,
                 now: Callable[[], datetime] = utcnow):
        self._db = db
        self._ledger = ledger
        self._memory = memory
        self._now = now
        self._caps = build_life_capabilities(memory, now)

    # ----------------------------------------------------------------------------------------- capabilities
    def capabilities(self) -> list[Capability]:
        return list(self._caps)  # type: ignore[return-value]

    # ----------------------------------------------------------------------------------------- ingestion
    def ingest(
        self,
        filename: str,
        content: str,
        *,
        now: datetime | None = None,
        extra_tags: list[str] | None = None,
        actor: str = "owner",
    ) -> IngestResult:
        """Parse a personal record file into typed records. Deterministic, idempotent, never raises on bad input."""
        at = now or self._now()
        parsed = parse_file(str(filename or ""), content if isinstance(content, str) else "", now=at,
                            extra_tags=extra_tags)
        if not isinstance(content, str):
            parsed.diagnostics.insert(0, "content must be text")
        result = IngestResult(skipped=parsed.skipped, diagnostics=list(parsed.diagnostics))
        present = 0
        for record in parsed.records:
            try:
                self._memory.get(record.id)
                present += 1
                continue
            except NotFound:
                pass
            try:
                self._memory.add(record)
            except HabitatError as exc:
                result.diagnostics.append(f"{record.subject}: not stored ({exc})")
                continue
            result.added += 1
            result.records.append(record.id)
        if present:
            result.diagnostics.append(f"{present} record(s) already present from an earlier ingestion; not added again")
        if result.added:
            self._ledger.append(
                K.WORLD_CHANGED, actor=actor,
                data={"organ": self.name, "change": "ingested", "simulated": False,
                      "detail": {"filename": str(filename), "added": result.added, "skipped": result.skipped}},
            )
        return result

    def signals(self, now: datetime | None = None) -> list[dict[str, Any]]:
        return compute_signals(self._memory, now or self._now())

    # ----------------------------------------------------------------------------------------- state
    def _domains(self) -> list[dict[str, Any]]:
        fn = getattr(self._memory, "domains", None)
        return fn() if callable(fn) else []

    def state(self) -> dict[str, Any]:
        recent = self._memory.query(status=("active",), since=_EPOCH, limit=10)
        proposed = self._memory.query(kinds=["interpretation"], status=("proposed",), since=_EPOCH, limit=50)
        return {
            "domains": self._domains(),
            "signals": self.signals(),
            "recent": [brief(r) for r in recent],
            "proposed": [{**brief(r), "evidence_refs": r.evidence_refs} for r in proposed],
        }

    # ----------------------------------------------------------------------------------------- owner
    def owner_actions(self) -> dict[str, dict[str, Any]]:
        rid = {"type": "object", "properties": {"record_id": {"type": "string"}}, "required": ["record_id"],
               "additionalProperties": False}
        return {
            "add": {
                "description": "State something directly (stored as your own active self-report).",
                "args": {"type": "object", "properties": {
                    "domain": {"type": "string"}, "subject": {"type": "string"}, "statement": {"type": "string"},
                    "kind": {"type": "string", "enum": list(_OWNER_KINDS)}},
                    "required": ["domain", "subject", "statement"], "additionalProperties": False},
            },
            "accept": {"description": "Accept a proposed interpretation: it becomes active.", "args": rid},
            "reject": {"description": "Reject a proposed interpretation (kept in history, never served).",
                       "args": rid},
            "retract": {"description": "Withdraw any record (kept in history, never served again).", "args": rid},
            "ingest": {
                "description": "Ingest a personal record file (.csv daily log, .md journal, .json records).",
                "args": {"type": "object", "properties": {"filename": {"type": "string"},
                                                           "content": {"type": "string"}},
                         "required": ["filename", "content"], "additionalProperties": False},
            },
        }

    def _changed(self, change: str, detail: dict[str, Any]) -> None:
        self._ledger.append(K.WORLD_CHANGED, actor="owner",
                            data={"organ": self.name, "change": change, "detail": detail, "simulated": False})

    def _record(self, args: dict[str, Any]) -> MemoryRecord:
        rid = args.get("record_id")
        if not isinstance(rid, str) or not rid:
            raise ValueError("record_id is required")
        try:
            return self._memory.get(rid)
        except NotFound as exc:
            raise ValueError(str(exc)) from exc

    def owner_act(self, action: str, args: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(args, dict):
            raise ValueError("args must be an object")
        if action == "add":
            kind = args.get("kind", "self_report") or "self_report"
            if kind not in _OWNER_KINDS:
                raise ValueError(f"kind must be one of {', '.join(_OWNER_KINDS)}")
            now = self._now()
            record = MemoryRecord(
                id=new_id("mem"), kind=kind, domain=_text(args, "domain", limit=60).lower(), occurred_at=now,
                subject=_text(args, "subject", limit=200), statement=_text(args, "statement", limit=4000),
                source="owner", status="active", valid_from=now, created_at=now,
            )
            self._memory.add(record)
            self._changed("record_added", {"record_id": record.id, "domain": record.domain})
            return record.model_dump(mode="json")
        if action in ("accept", "reject"):
            record = self._record(args)
            if record.status != "proposed":
                raise ValueError(f"record {record.id} is {record.status}, not proposed")
            new = self._memory.revise(record.id, status="active" if action == "accept" else "retracted")
            self._changed(f"record_{action}ed", {"record_id": record.id, "status": new.status})
            return new.model_dump(mode="json")
        if action == "retract":
            record = self._record(args)
            if record.status == "retracted":
                raise ValueError(f"record {record.id} is already retracted")
            new = self._memory.revise(record.id, status="retracted")
            self._changed("record_retracted", {"record_id": record.id, "status": new.status})
            return new.model_dump(mode="json")
        if action == "ingest":
            filename = _text(args, "filename", limit=255)
            content = args.get("content")
            if not isinstance(content, str):
                raise ValueError("content must be text")
            return self.ingest(filename, content).model_dump()
        raise ValueError(f"unknown action: {action}")

    # ----------------------------------------------------------------------------------------- seed
    def seed(self, *, profile: str = "researcher", now: datetime | None = None) -> None:
        """Fill with the synthetic life of the fictional owner, dated relative to ``now``. Idempotent."""
        at = now or self._now()
        result = seed_life(self._memory, self.ingest, now=at, profile=profile)
        if result["seeded"]:
            self._ledger.append(
                K.WORLD_CHANGED, actor="habitat",
                data={"organ": self.name, "change": "seeded", "simulated": False,
                      "detail": {"profile": profile, "added": result["added"], "synthetic": True}},
            )


def create_life(db: Database, ledger: Ledger, memory: MemoryService, *,
                now: Callable[[], datetime] = utcnow) -> LifeOrgan:
    return LifeOrgan(db, ledger, memory, now=now)
