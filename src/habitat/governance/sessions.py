"""Session registry: bearer tokens for inhabitant processes, persisted in SQLite.

Only the sha256 of a token is stored. A mission has at most one active session at a time; this is enforced by
a partial unique index, not just by a check, so two concurrent ``issue`` calls cannot both succeed.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
from datetime import datetime

from habitat.contracts.common import KillEngaged, LeaseConflict, NotFound, PolicyDenied, Unauthorized, new_id, utcnow
from habitat.contracts.events import K, Ledger
from habitat.contracts.governance import Session
from habitat.store import Database

from ._killstate import KillState

TOKEN_PREFIX = "hab_"

_DDL = """
CREATE TABLE IF NOT EXISTS gov_sessions (
    id TEXT PRIMARY KEY,
    mission_id TEXT NOT NULL,
    runtime TEXT NOT NULL,
    model TEXT NOT NULL,
    state TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    attested_tools TEXT,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    end_reason TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS gov_sessions_one_active
    ON gov_sessions (mission_id) WHERE state = 'active';
"""


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _row_to_session(row: sqlite3.Row) -> Session:
    return Session(
        id=row["id"],
        mission_id=row["mission_id"],
        runtime=row["runtime"],
        model=row["model"],
        state=row["state"],
        attested_tools=json.loads(row["attested_tools"]) if row["attested_tools"] else None,
        started_at=datetime.fromisoformat(row["started_at"]),
        ended_at=datetime.fromisoformat(row["ended_at"]) if row["ended_at"] else None,
        end_reason=row["end_reason"],
    )


class SqliteSessionRegistry:
    def __init__(self, db: Database, ledger: Ledger, kill: KillState):
        self._db = db
        self._ledger = ledger
        self._kill = kill
        db.script(_DDL)

    # -- issuing and authenticating ---------------------------------------------------------------
    def issue(self, *, mission_id: str, runtime: str, model: str) -> tuple[Session, str]:
        if self._kill.engaged():
            raise KillEngaged("The kill switch is engaged; no session may be issued until the owner resets it.")
        token = TOKEN_PREFIX + secrets.token_urlsafe(32)
        session = Session(id=new_id("ses"), mission_id=mission_id, runtime=runtime, model=model)
        try:
            with self._db.transaction():
                if self._kill.engaged():
                    raise KillEngaged("The kill switch is engaged.")
                self._db.execute(
                    "INSERT INTO gov_sessions (id, mission_id, runtime, model, state, token_hash, started_at) "
                    "VALUES (?, ?, ?, ?, 'active', ?, ?)",
                    (session.id, mission_id, runtime, model, _hash(token), session.started_at.isoformat()),
                )
        except sqlite3.IntegrityError as exc:
            raise LeaseConflict(f"Mission {mission_id} already has an active session.") from exc
        self._ledger.append(
            K.SESSION_ISSUED, mission_id=mission_id, session_id=session.id, data={"runtime": runtime, "model": model}
        )
        return session, token

    def authenticate(self, token: str) -> Session:
        if not isinstance(token, str) or not token.startswith(TOKEN_PREFIX) or len(token) > 256:
            raise Unauthorized("Unknown session token.")
        presented = _hash(token)
        row = self._db.one("SELECT * FROM gov_sessions WHERE token_hash = ?", (presented,))
        if row is None or not hmac.compare_digest(row["token_hash"], presented):
            raise Unauthorized("Unknown session token.")
        if row["state"] != "active":
            raise Unauthorized(f"Session is {row['state']}.")
        if self._kill.engaged():
            raise Unauthorized("The kill switch is engaged.")
        return _row_to_session(row)

    # -- attestation --------------------------------------------------------------------------------
    def attest(self, session_id: str, tool_names: list[str], *, permitted: list[str]) -> None:
        session = self.get(session_id)
        if session.state != "active":
            raise PolicyDenied("session.state", f"Session is {session.state}; it cannot be attested.")
        names = [str(t) for t in tool_names]
        allowed = set(permitted)
        foreign = [t for t in names if t not in allowed or not isinstance(t, str)]
        self._db.execute("UPDATE gov_sessions SET attested_tools = ? WHERE id = ?", (json.dumps(names), session_id))
        if foreign:
            reason = "runtime exposes tools outside the habitat's permitted set"
            self.revoke(session_id, reason=f"attestation failed: {reason}")
            self._ledger.append(
                K.SESSION_REJECTED,
                mission_id=session.mission_id,
                session_id=session_id,
                data={"reason": reason, "foreign_tools": foreign},
            )
            raise PolicyDenied("session.attestation", f"The runtime exposes tools that are not permitted: {foreign}.")
        self._ledger.append(
            K.SESSION_ATTESTED, mission_id=session.mission_id, session_id=session_id, data={"tool_names": names}
        )

    # -- ending -------------------------------------------------------------------------------------
    def revoke(self, session_id: str, *, reason: str) -> None:
        session = self.get(session_id)
        cur = self._db.execute(
            "UPDATE gov_sessions SET state = 'revoked', ended_at = ?, end_reason = ? WHERE id = ? AND state = 'active'",
            (utcnow().isoformat(), reason, session_id),
        )
        if cur.rowcount:
            self._ledger.append(
                K.SESSION_REVOKED, mission_id=session.mission_id, session_id=session_id, data={"reason": reason}
            )

    def revoke_all(self, *, reason: str) -> list[str]:
        revoked: list[str] = []
        for s in self.active():
            self.revoke(s.id, reason=reason)
            revoked.append(s.id)
        return revoked

    def mark_exited(self, session_id: str, *, exit_code: int | None) -> None:
        session = self.get(session_id)
        now = utcnow().isoformat()
        self._db.execute(
            "UPDATE gov_sessions SET state = 'exited', ended_at = ?, end_reason = ? WHERE id = ? AND state = 'active'",
            (now, f"exited ({exit_code})", session_id),
        )
        self._db.execute("UPDATE gov_sessions SET ended_at = ? WHERE id = ? AND ended_at IS NULL", (now, session_id))
        self._ledger.append(
            K.SESSION_EXITED, mission_id=session.mission_id, session_id=session_id, data={"exit_code": exit_code}
        )

    # -- reading ------------------------------------------------------------------------------------
    def get(self, session_id: str) -> Session:
        row = self._db.one("SELECT * FROM gov_sessions WHERE id = ?", (session_id,))
        if row is None:
            raise NotFound(f"No session {session_id}.")
        return _row_to_session(row)

    def active(self) -> list[Session]:
        rows = self._db.query("SELECT * FROM gov_sessions WHERE state = 'active' ORDER BY started_at, id")
        return [_row_to_session(r) for r in rows]
