"""SQLite-backed ``MissionService``.

Every state transition runs inside ``db.transaction()`` and appends its ledger event inside the same
transaction, so the state row and the event commit or roll back together.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta
from typing import Any, Callable, Literal, Sequence

from habitat.contracts.common import HabitatError, LeaseConflict, NotFound, new_id, utcnow
from habitat.contracts.events import K, Ledger
from habitat.contracts.missions import (
    Checkpoint,
    Grant,
    Mission,
    MissionState,
    Responsibility,
    VerificationResult,
)
from habitat.store import Database

_DDL = """
CREATE TABLE IF NOT EXISTS missions (
    id TEXT PRIMARY KEY,
    responsibility TEXT NOT NULL,
    objective TEXT NOT NULL,
    observation_id TEXT,
    state TEXT NOT NULL,
    grant_json TEXT NOT NULL,
    attempt INTEGER NOT NULL DEFAULT 0,
    lease_session TEXT,
    lease_expires TEXT,
    dedupe_key TEXT UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    outcome TEXT,
    summary TEXT,
    context_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS missions_state ON missions(state, created_at);
CREATE TABLE IF NOT EXISTS checkpoints (
    mission_id TEXT NOT NULL REFERENCES missions(id),
    seq INTEGER NOT NULL,
    session_id TEXT NOT NULL,
    done TEXT NOT NULL,
    next_intent TEXT NOT NULL,
    ts TEXT NOT NULL,
    PRIMARY KEY (mission_id, seq)
);
"""

_TERMINAL = {MissionState.COMPLETED, MissionState.FAILED, MissionState.CANCELLED}


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt is not None else None


def _dt(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


def _row_to_mission(row: Any) -> Mission:
    return Mission(
        id=row["id"],
        responsibility=row["responsibility"],
        objective=row["objective"],
        observation_id=row["observation_id"],
        state=MissionState(row["state"]),
        grant=Grant.model_validate_json(row["grant_json"]),
        attempt=row["attempt"],
        lease_session=row["lease_session"],
        lease_expires=_dt(row["lease_expires"]),
        dedupe_key=row["dedupe_key"],
        created_at=_dt(row["created_at"]),
        updated_at=_dt(row["updated_at"]),
        outcome=row["outcome"],
        summary=row["summary"],
        context=json.loads(row["context_json"] or "{}") if "context_json" in row.keys() else {},
    )


class SqliteMissionService:
    def __init__(self, db: Database, ledger: Ledger, *, now: Callable[[], datetime] = utcnow):
        self._db = db
        self._ledger = ledger
        self._now = now
        self._db.script(_DDL)
        if "context_json" not in {r["name"] for r in self._db.query("PRAGMA table_info(missions)")}:
            self._db.execute("ALTER TABLE missions ADD COLUMN context_json TEXT NOT NULL DEFAULT '{}'")
        self._responsibilities: dict[str, Responsibility] = {}
        self._reg_lock = threading.Lock()

    # -- responsibilities -------------------------------------------------------------------------------------
    def register(self, responsibility: Responsibility) -> None:
        with self._reg_lock:
            self._responsibilities[responsibility.name] = responsibility

    def responsibility(self, name: str) -> Responsibility:
        with self._reg_lock:
            r = self._responsibilities.get(name)
        if r is None:
            raise NotFound(f"unknown responsibility: {name}")
        return r

    # -- queries ----------------------------------------------------------------------------------------------
    def get(self, mission_id: str) -> Mission:
        row = self._db.one("SELECT * FROM missions WHERE id = ?", (mission_id,))
        if row is None:
            raise NotFound(f"unknown mission: {mission_id}")
        return _row_to_mission(row)

    def list(self, *, states: Sequence[MissionState] | None = None) -> list[Mission]:
        sql = "SELECT * FROM missions"
        params: list[Any] = []
        if states is not None:
            states = [MissionState(s).value for s in states]
            if not states:
                return []
            sql += f" WHERE state IN ({','.join('?' * len(states))})"
            params.extend(states)
        sql += " ORDER BY created_at, rowid"
        return [_row_to_mission(r) for r in self._db.query(sql, params)]

    def checkpoints(self, mission_id: str) -> list[Checkpoint]:
        rows = self._db.query("SELECT * FROM checkpoints WHERE mission_id = ? ORDER BY seq", (mission_id,))
        return [
            Checkpoint(
                mission_id=r["mission_id"],
                seq=r["seq"],
                session_id=r["session_id"],
                done=json.loads(r["done"]),
                next_intent=r["next_intent"],
                ts=_dt(r["ts"]),
            )
            for r in rows
        ]

    # -- transitions ------------------------------------------------------------------------------------------
    def create(
        self,
        responsibility: str,
        *,
        observation_id: str | None = None,
        objective: str,
        dedupe_key: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> Mission:
        resp = self.responsibility(responsibility)
        grant = resp.grant.model_copy(deep=True)
        with self._db.transaction() as db:
            if dedupe_key is not None:
                row = db.one("SELECT * FROM missions WHERE dedupe_key = ?", (dedupe_key,))
                if row is not None:
                    return _row_to_mission(row)
            now = self._now()
            mission = Mission(
                id=new_id("mis"),
                responsibility=resp.name,
                objective=objective,
                observation_id=observation_id,
                grant=grant,
                dedupe_key=dedupe_key,
                context=dict(context or {}),
                created_at=now,
                updated_at=now,
            )
            db.execute(
                "INSERT INTO missions(id, responsibility, objective, observation_id, state, grant_json, attempt,"
                " dedupe_key, created_at, updated_at, context_json) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    mission.id, mission.responsibility, objective, observation_id, MissionState.PENDING.value,
                    grant.model_dump_json(), 0, dedupe_key, _iso(now), _iso(now), json.dumps(mission.context),
                ),
            )
            self._ledger.append(
                K.MISSION_CREATED,
                mission_id=mission.id,
                data={
                    "responsibility": resp.name,
                    "objective": objective,
                    "observation_id": observation_id,
                    "grant": grant.model_dump(mode="json"),
                    "context": mission.context,
                },
            )
        return mission

    def next_pending(self) -> Mission | None:
        self._reclaim_expired()
        row = self._db.one(
            "SELECT * FROM missions WHERE state = ? ORDER BY created_at, rowid LIMIT 1",
            (MissionState.PENDING.value,),
        )
        return _row_to_mission(row) if row is not None else None

    def _reclaim_expired(self) -> None:
        now = self._now()
        rows = self._db.query(
            "SELECT id, lease_expires FROM missions WHERE state = ?", (MissionState.CLAIMED.value,)
        )
        for r in rows:
            expires = _dt(r["lease_expires"])
            if expires is None or expires <= now:
                self.release(r["id"], reason="lease expired")

    def claim(self, mission_id: str, session_id: str, *, lease_seconds: int = 120) -> Mission:
        with self._db.transaction() as db:
            now = self._now()
            expires = now + timedelta(seconds=lease_seconds)
            cur = db.execute(
                "UPDATE missions SET state = ?, lease_session = ?, lease_expires = ?, attempt = attempt + 1,"
                " updated_at = ? WHERE id = ? AND state = ?",
                (MissionState.CLAIMED.value, session_id, _iso(expires), _iso(now), mission_id,
                 MissionState.PENDING.value),
            )
            if cur.rowcount != 1:
                self.get(mission_id)  # raises NotFound for an unknown id
                raise LeaseConflict(f"mission {mission_id} is not pending")
            mission = self.get(mission_id)
            self._ledger.append(
                K.MISSION_CLAIMED,
                mission_id=mission_id,
                session_id=session_id,
                data={"attempt": mission.attempt, "lease_expires": _iso(expires)},
            )
        return mission

    def _require_holder(self, mission_id: str, session_id: str) -> Mission:
        mission = self.get(mission_id)
        if mission.state != MissionState.CLAIMED or mission.lease_session != session_id:
            raise LeaseConflict(f"session {session_id} does not hold mission {mission_id}")
        return mission

    def renew(self, mission_id: str, session_id: str, *, lease_seconds: int = 120) -> None:
        with self._db.transaction() as db:
            self._require_holder(mission_id, session_id)
            now = self._now()
            db.execute(
                "UPDATE missions SET lease_expires = ?, updated_at = ? WHERE id = ?",
                (_iso(now + timedelta(seconds=lease_seconds)), _iso(now), mission_id),
            )

    def checkpoint(self, mission_id: str, session_id: str, *, done: list[str], next_intent: str) -> Checkpoint:
        with self._db.transaction() as db:
            self._require_holder(mission_id, session_id)
            row = db.one("SELECT COALESCE(MAX(seq), 0) AS m FROM checkpoints WHERE mission_id = ?", (mission_id,))
            cp = Checkpoint(
                mission_id=mission_id,
                seq=int(row["m"]) + 1,
                session_id=session_id,
                done=list(done),
                next_intent=next_intent,
                ts=self._now(),
            )
            db.execute(
                "INSERT INTO checkpoints(mission_id, seq, session_id, done, next_intent, ts) VALUES (?,?,?,?,?,?)",
                (mission_id, cp.seq, session_id, json.dumps(cp.done, ensure_ascii=False), next_intent, _iso(cp.ts)),
            )
            self._ledger.append(
                K.MISSION_CHECKPOINTED,
                mission_id=mission_id,
                session_id=session_id,
                actor=f"inhabitant:{session_id}",
                data={"done": cp.done, "next_intent": next_intent},
            )
        return cp

    def report(
        self, mission_id: str, session_id: str, *, outcome: Literal["done", "blocked", "failed"], summary: str
    ) -> Mission:
        if outcome not in ("done", "blocked", "failed"):
            raise ValueError(f"unknown outcome: {outcome}")
        with self._db.transaction() as db:
            self._require_holder(mission_id, session_id)
            now = self._now()
            db.execute(
                "UPDATE missions SET outcome = ?, summary = ?, updated_at = ? WHERE id = ?",
                (outcome, summary, _iso(now), mission_id),
            )
            self._ledger.append(
                K.MISSION_REPORTED,
                mission_id=mission_id,
                session_id=session_id,
                actor=f"inhabitant:{session_id}",
                data={"outcome": outcome, "summary": summary},
            )
            if outcome == "done":
                db.execute(
                    "UPDATE missions SET state = ?, lease_expires = NULL WHERE id = ?",
                    (MissionState.REPORTED.value, mission_id),
                )
            elif outcome == "blocked":
                db.execute(
                    "UPDATE missions SET state = ?, lease_expires = NULL WHERE id = ?",
                    (MissionState.BLOCKED.value, mission_id),
                )
                self._ledger.append(
                    K.MISSION_BLOCKED, mission_id=mission_id, session_id=session_id, data={"reason": summary}
                )
            else:
                self._release_locked(mission_id, reason=summary)
            return self.get(mission_id)

    def release(self, mission_id: str, *, reason: str) -> Mission:
        with self._db.transaction():
            self._release_locked(mission_id, reason=reason)
            return self.get(mission_id)

    def _release_locked(self, mission_id: str, *, reason: str) -> None:
        mission = self.get(mission_id)
        if mission.state not in (MissionState.CLAIMED, MissionState.REPORTED):
            return  # idempotent: already pending, blocked or terminal
        now = self._now()
        session_id = mission.lease_session
        if mission.attempt >= mission.grant.budget.max_attempts:
            self._db.execute(
                "UPDATE missions SET state = ?, lease_session = NULL, lease_expires = NULL, updated_at = ?"
                " WHERE id = ?",
                (MissionState.FAILED.value, _iso(now), mission_id),
            )
            self._ledger.append(
                K.MISSION_FAILED,
                mission_id=mission_id,
                session_id=session_id,
                data={"reason": f"{reason} (attempts exhausted: {mission.attempt})"},
            )
        else:
            self._db.execute(
                "UPDATE missions SET state = ?, lease_session = NULL, lease_expires = NULL, updated_at = ?"
                " WHERE id = ?",
                (MissionState.PENDING.value, _iso(now), mission_id),
            )
            self._ledger.append(
                K.MISSION_RELEASED, mission_id=mission_id, session_id=session_id, data={"reason": reason}
            )

    def conclude(self, mission_id: str, result: VerificationResult, *, repairable: bool = True) -> Mission:
        with self._db.transaction() as db:
            mission = self.get(mission_id)
            if mission.state in _TERMINAL:
                return mission
            if mission.state != MissionState.REPORTED:
                raise HabitatError(f"mission {mission_id} is {mission.state.value}, not reported")
            self._ledger.append(
                K.MISSION_VERIFIED,
                mission_id=mission_id,
                session_id=mission.lease_session,
                data={"passed": result.passed, "checks": [c.model_dump(mode="json") for c in result.checks]},
            )
            if result.passed:
                db.execute(
                    "UPDATE missions SET state = ?, lease_session = NULL, lease_expires = NULL, updated_at = ?"
                    " WHERE id = ?",
                    (MissionState.COMPLETED.value, _iso(self._now()), mission_id),
                )
                self._ledger.append(K.MISSION_COMPLETED, mission_id=mission_id, session_id=mission.lease_session)
            else:
                failed = [c.name for c in result.checks if not c.passed]
                reason = "verification failed" + (f": {', '.join(failed)}" if failed else "")
                if repairable:
                    self._release_locked(mission_id, reason=reason)
                else:
                    # Another attempt could not fix this (the effect has landed and cannot be redone).
                    # Stop cleanly and hand it to the owner instead of spending on futile retries.
                    db.execute(
                        "UPDATE missions SET state = ?, lease_session = NULL, lease_expires = NULL, updated_at = ?"
                        " WHERE id = ?",
                        (MissionState.BLOCKED.value, _iso(self._now()), mission_id),
                    )
                    self._ledger.append(
                        K.MISSION_BLOCKED, mission_id=mission_id, session_id=mission.lease_session,
                        data={"reason": f"{reason}. The result already landed and cannot be repaired by another "
                                        "attempt; the owner needs to look at it."},
                    )
            return self.get(mission_id)


def create_missions(
    db: Database, ledger: Ledger, *, now: Callable[[], datetime] = utcnow
) -> SqliteMissionService:
    return SqliteMissionService(db, ledger, now=now)
