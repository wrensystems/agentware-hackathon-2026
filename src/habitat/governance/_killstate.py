"""Persisted engaged flag shared by the session registry, call registry, policy and kill switch.

A restart must never silently disarm the kill switch, so the flag lives in SQLite and is loaded on start.
"""
from __future__ import annotations

from habitat.contracts.common import utcnow
from habitat.store import Database

_DDL = """
CREATE TABLE IF NOT EXISTS gov_kill (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    engaged INTEGER NOT NULL,
    reason TEXT,
    changed_at TEXT NOT NULL
);
"""


class KillState:
    def __init__(self, db: Database):
        self._db = db
        db.script(_DDL)
        row = db.one("SELECT engaged FROM gov_kill WHERE id = 1")
        self._engaged = bool(row["engaged"]) if row else False

    def engaged(self) -> bool:
        return self._engaged

    def set(self, engaged: bool, reason: str | None) -> None:
        # Memory first: if persisting fails while engaging, this process still refuses new work.
        if engaged:
            self._engaged = True
        self._db.execute(
            "INSERT INTO gov_kill (id, engaged, reason, changed_at) VALUES (1, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET engaged = excluded.engaged, reason = excluded.reason, "
            "changed_at = excluded.changed_at",
            (1 if engaged else 0, reason, utcnow().isoformat()),
        )
        self._engaged = engaged
