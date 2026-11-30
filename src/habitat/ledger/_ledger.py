"""SQLite-backed implementation of the ``Ledger`` protocol.

Ordering guarantee: every append (insert + fan-out to subscribers) and every subscriber registration happens
while holding the database's transaction lock. A subscriber therefore sees a consistent cut: everything with
``seq <= high_water`` is in its replay, everything after arrives through its live queue. Duplicates are
discarded by ``seq`` as a second line of defence.

Known limitation: fan-out happens when the event is inserted. If the append joined an outer transaction that
later rolls back, live subscribers will already have seen an event that was never committed.
"""
from __future__ import annotations

import asyncio
import json
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Sequence

from habitat.contracts.events import Event
from habitat.store import Database

_DDL = """
CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    kind TEXT NOT NULL,
    mission_id TEXT,
    session_id TEXT,
    actor TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_mission ON events(mission_id);
CREATE INDEX IF NOT EXISTS events_kind ON events(kind);
CREATE INDEX IF NOT EXISTS events_session ON events(session_id);
CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
BEGIN
    SELECT RAISE(ABORT, 'events are append-only');
END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
BEGIN
    SELECT RAISE(ABORT, 'events are append-only');
END;
"""


def _row_to_event(row: Any) -> Event:
    return Event(
        seq=row["seq"],
        ts=datetime.fromisoformat(row["ts"]),
        kind=row["kind"],
        mission_id=row["mission_id"],
        session_id=row["session_id"],
        actor=row["actor"],
        data=json.loads(row["data"]),
    )


class LedgerSubscription:
    """Async iterator over replayed then live events. Implements the ``Subscription`` protocol."""

    def __init__(self, ledger: "SqliteLedger", loop: asyncio.AbstractEventLoop, replay: list[Event]):
        self._ledger = ledger
        self._loop = loop
        self._replay = list(replay)
        self._queue: asyncio.Queue[Event | None] = asyncio.Queue()
        self._last_seq = 0
        self._closed = False

    # called by the ledger (any thread) while it holds the database lock
    def _deliver(self, event: Event) -> bool:
        if self._closed:
            return False
        try:
            self._loop.call_soon_threadsafe(self._queue.put_nowait, event)
        except RuntimeError:  # loop closed
            self._closed = True
            return False
        return True

    def __aiter__(self) -> "LedgerSubscription":
        return self

    async def __anext__(self) -> Event:
        while True:
            if self._replay:
                event = self._replay.pop(0)
            else:
                if self._closed and self._queue.empty():
                    raise StopAsyncIteration
                event = await self._queue.get()
                if event is None:
                    raise StopAsyncIteration
            if event.seq <= self._last_seq:
                continue
            self._last_seq = event.seq
            return event

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._ledger._unsubscribe(self)
        try:
            self._loop.call_soon_threadsafe(self._queue.put_nowait, None)
        except RuntimeError:
            pass


class SqliteLedger:
    def __init__(self, db: Database):
        self._db = db
        self._db.script(_DDL)
        self._subs: list[LedgerSubscription] = []
        self._subs_lock = threading.Lock()

    def append(
        self,
        kind: str,
        *,
        mission_id: str | None = None,
        session_id: str | None = None,
        actor: str = "habitat",
        data: dict[str, Any] | None = None,
    ) -> Event:
        event = Event(
            kind=kind, mission_id=mission_id, session_id=session_id, actor=actor, data=dict(data or {})
        )
        payload = json.dumps(event.data, ensure_ascii=False, sort_keys=True, default=str)
        # round-trip the data so subscribers and readers see identical values
        event.data = json.loads(payload)
        with self._db.transaction() as db:
            cur = db.execute(
                "INSERT INTO events(ts, kind, mission_id, session_id, actor, data) VALUES (?,?,?,?,?,?)",
                (event.ts.isoformat(), kind, mission_id, session_id, actor, payload),
            )
            event.seq = int(cur.lastrowid)
            with self._subs_lock:
                subs = list(self._subs)
            dead = [s for s in subs if not s._deliver(event)]
            if dead:
                with self._subs_lock:
                    self._subs = [s for s in self._subs if s not in dead]
        return event

    def read(
        self,
        *,
        after_seq: int = 0,
        mission_id: str | None = None,
        session_id: str | None = None,
        kinds: Sequence[str] | None = None,
        limit: int | None = None,
    ) -> list[Event]:
        sql = "SELECT * FROM events WHERE seq > ?"
        params: list[Any] = [after_seq]
        if mission_id is not None:
            sql += " AND mission_id = ?"
            params.append(mission_id)
        if session_id is not None:
            sql += " AND session_id = ?"
            params.append(session_id)
        if kinds is not None:
            kinds = list(kinds)
            if not kinds:
                return []
            sql += f" AND kind IN ({','.join('?' * len(kinds))})"
            params.extend(kinds)
        sql += " ORDER BY seq"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(int(limit))
        return [_row_to_event(r) for r in self._db.query(sql, params)]

    def subscribe(self, *, after_seq: int | None = None) -> LedgerSubscription:
        """Must be called from a running event loop; events are delivered on that loop."""
        loop = asyncio.get_running_loop()
        with self._db.transaction():
            replay = self.read(after_seq=after_seq) if after_seq is not None else []
            sub = LedgerSubscription(self, loop, replay)
            with self._subs_lock:
                self._subs.append(sub)
        return sub

    def _unsubscribe(self, sub: LedgerSubscription) -> None:
        with self._subs_lock:
            self._subs = [s for s in self._subs if s is not sub]

    def export_jsonl(self, path: str, *, mission_id: str | None = None) -> int:
        events = self.read(mission_id=mission_id)
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("w", encoding="utf-8", newline="\n") as f:
            for e in events:
                f.write(e.model_dump_json())
                f.write("\n")
        return len(events)

    def subscriber_count(self) -> int:
        with self._subs_lock:
            return len(self._subs)


def open_ledger(db: Database) -> SqliteLedger:
    return SqliteLedger(db)


__all__ = ["SqliteLedger", "LedgerSubscription", "open_ledger"]
