"""Approvals: the one way authority is widened, and only the owner can do it.

When policy refuses a request with ``needs_owner``, the habitat records exactly what was asked — the
capability and its arguments — as a pending approval. Nothing an inhabitant says or reads can grant it.
If the owner approves, the habitat itself carries out *that exact request*, once, and says so in the
conversation. If the owner denies it, nothing happens. Either way the decision is in the ledger.
"""
from __future__ import annotations

import json
from typing import Any

from habitat.contracts import K, Ledger, NotFound, canonical_json, digest, new_id, utcnow
from habitat.store import Database

_DDL = """
CREATE TABLE IF NOT EXISTS approvals (
    id TEXT PRIMARY KEY, mission_id TEXT NOT NULL, session_id TEXT, thread_id TEXT, capability TEXT NOT NULL,
    args_json TEXT NOT NULL, args_digest TEXT NOT NULL, rule TEXT NOT NULL, reason TEXT NOT NULL,
    state TEXT NOT NULL, requested_at TEXT NOT NULL, decided_at TEXT, outcome TEXT
);
CREATE INDEX IF NOT EXISTS approvals_state ON approvals(state, requested_at);
"""


def _preview(args: dict[str, Any]) -> dict[str, Any]:
    return {k: (v if not isinstance(v, str) or len(v) <= 300 else v[:300] + "…") for k, v in args.items()}


class ApprovalStore:
    def __init__(self, db: Database, ledger: Ledger):
        self._db, self._ledger = db, ledger
        db.script(_DDL)

    def _row(self, row) -> dict[str, Any]:
        args = json.loads(row["args_json"])
        return {"id": row["id"], "mission_id": row["mission_id"], "session_id": row["session_id"],
                "thread_id": row["thread_id"], "capability": row["capability"], "args": args,
                "args_preview": _preview(args), "rule": row["rule"], "reason": row["reason"], "state": row["state"],
                "requested_at": row["requested_at"], "decided_at": row["decided_at"], "outcome": row["outcome"]}

    def request(self, *, mission_id: str, session_id: str, thread_id: str | None, capability: str,
                args: dict[str, Any], rule: str, reason: str) -> dict[str, Any]:
        """Record a pending approval. The same request asked again while pending is the same approval."""
        d = digest({"capability": capability, "args": args})
        row = self._db.one("SELECT * FROM approvals WHERE args_digest = ? AND state = 'pending'", (d,))
        if row is not None:
            return self._row(row)
        aid = new_id("apr")
        self._db.execute(
            "INSERT INTO approvals(id, mission_id, session_id, thread_id, capability, args_json, args_digest, rule,"
            " reason, state, requested_at) VALUES (?,?,?,?,?,?,?,?,?,'pending',?)",
            (aid, mission_id, session_id, thread_id, capability, canonical_json(args), d, rule, reason, utcnow().isoformat()))
        self._ledger.append(K.APPROVAL_REQUESTED, mission_id=mission_id, session_id=session_id, actor="habitat",
                            data={"approval_id": aid, "capability": capability, "rule": rule, "reason": reason,
                                  "args_preview": _preview(args), "thread_id": thread_id})
        return self.get(aid)

    def get(self, approval_id: str) -> dict[str, Any]:
        row = self._db.one("SELECT * FROM approvals WHERE id = ?", (approval_id,))
        if row is None:
            raise NotFound(f"no approval {approval_id}")
        return self._row(row)

    def list(self, *, state: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        if state:
            rows = self._db.query("SELECT * FROM approvals WHERE state = ? ORDER BY requested_at DESC LIMIT ?", (state, limit))
        else:
            rows = self._db.query("SELECT * FROM approvals ORDER BY requested_at DESC LIMIT ?", (limit,))
        return [self._row(r) for r in rows]

    def decide(self, approval_id: str, *, granted: bool) -> dict[str, Any]:
        """The owner's decision. Only a pending approval can be decided; deciding twice changes nothing."""
        current = self.get(approval_id)
        if current["state"] != "pending":
            return current
        state = "granted" if granted else "denied"
        self._db.execute("UPDATE approvals SET state = ?, decided_at = ? WHERE id = ? AND state = 'pending'",
                         (state, utcnow().isoformat(), approval_id))
        self._ledger.append(K.APPROVAL_GRANTED if granted else K.APPROVAL_DENIED, mission_id=current["mission_id"],
                            actor="owner", data={"approval_id": approval_id, "capability": current["capability"]})
        return self.get(approval_id)

    def used(self, approval_id: str, *, call_id: str, outcome: str) -> dict[str, Any]:
        self._db.execute("UPDATE approvals SET state = 'used', outcome = ? WHERE id = ? AND state = 'granted'",
                         (outcome[:400], approval_id))
        self._ledger.append(K.APPROVAL_USED, mission_id=self.get(approval_id)["mission_id"], actor="habitat",
                            data={"approval_id": approval_id, "call_id": call_id, "outcome": outcome[:400]})
        return self.get(approval_id)
