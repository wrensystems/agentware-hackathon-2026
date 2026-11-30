"""Approvals: the one way authority is widened, and only the owner can do it.

When policy refuses a request with ``needs_owner``, the habitat records exactly what was asked — the
capability and its arguments, with a digest of both — as a pending approval, together with the one rule that
objected. Nothing an inhabitant says or reads can grant it. If the owner approves, the habitat re-checks that
exact request against the world as it is *now*, and carries it out once only if the sole objection is still
the rule the owner approved (or there is none). A request expires if the owner does not decide in time.
Either way the decision is in the ledger.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any, Callable

from habitat.contracts import K, Ledger, NotFound, canonical_json, digest, new_id, utcnow
from habitat.store import Database

# How long the owner has to decide. After this a request is expired and can no longer be approved.
APPROVAL_TTL = timedelta(hours=24)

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


def request_digest(capability: str, args: dict[str, Any]) -> str:
    return digest({"capability": capability, "args": args})


# ---------------------------------------------------------------------- presentation (for the owner)
def _when(value: Any) -> str:
    try:
        dt = datetime.fromisoformat(str(value))
    except ValueError:
        return f"“{value}”"
    hour = dt.hour % 12 or 12
    return f"{dt:%a} {dt.day} {dt:%b} {hour}:{dt:%M} {'am' if dt.hour < 12 else 'pm'}"


def _quoted(text: Any, limit: int = 120) -> str:
    """Text an inhabitant supplied, marked as such so it is never read as the habitat's own words."""
    s = str(text)
    s = s if len(s) <= limit else s[:limit] + "…"
    return f"“{s}” (the inhabitant's words)"


def _name(item: dict[str, Any] | None, fallback_id: Any) -> str:
    if item is None:
        return f"item {fallback_id} (no longer found)"
    title = item.get("title", fallback_id)
    if str(item.get("created_by", "")).startswith("inhabitant"):
        return f"{_quoted(title)}"
    return f"'{title}'"


def _find(organs: dict[str, Any], organ: str, key: str, item_id: Any) -> dict[str, Any] | None:
    try:
        items = organs[organ].state().get(key, [])
    except Exception:
        return None
    return next((x for x in items if x.get("id") == item_id), None)


def describe(approval: dict[str, Any], organs: dict[str, Any]) -> str:
    """One plain sentence: what will happen if the owner allows this. Built only from the stored request and the
    organs' current state; anything that came from an inhabitant is quoted as such."""
    cap, args = approval["capability"], approval["args"]
    try:
        if cap.startswith("calendar_") and "event_id" in args:
            ev = _find(organs, "calendar", "events", args["event_id"])
            name = _name(ev, args["event_id"])
            if cap == "calendar_move":
                frm = f" from {_when(ev['start'])}" if ev else ""
                return f"Move {name}{frm} to {_when(args.get('start'))}."
            if cap == "calendar_cancel":
                when = f" ({_when(ev['start'])})" if ev else ""
                why = f"; reason given: {_quoted(args['reason'])}" if args.get("reason") else ""
                return f"Cancel {name}{when}{why}."
        if cap == "task_update" and "task_id" in args:
            task = _find(organs, "tasks", "tasks", args["task_id"])
            parts = []
            if "status" in args:
                parts.append({"done": "mark it done", "dropped": "drop it", "open": "reopen it"}.get(args["status"],
                                                                                                   "change its status"))
            if "due" in args:
                parts.append("clear its due date" if args["due"] is None else f"set its due date to {args['due']}")
            if "priority" in args:
                parts.append(f"set its priority to {args['priority']}")
            if "notes" in args:
                parts.append(f"set its notes to {_quoted(args['notes'])}")
            return f"On the task {_name(task, args['task_id'])}: {', '.join(parts) or 'change it'}."
        if cap == "home_set" and "device" in args:
            return (f"Set the simulated home device '{args['device']}': {args.get('setting')} to "
                    f"{json.dumps(args.get('value'))}.")
    except Exception:
        pass
    shown = ", ".join(f"{k} = {_quoted(v) if isinstance(v, str) else json.dumps(v)}" for k, v in args.items())
    return f"Run {cap} with {shown or 'no arguments'}."


class ApprovalStore:
    def __init__(self, db: Database, ledger: Ledger, *, clock: Callable[[], datetime] = utcnow,
                 ttl: timedelta = APPROVAL_TTL):
        self._db, self._ledger, self._clock, self._ttl = db, ledger, clock, ttl
        db.script(_DDL)

    def _row(self, row) -> dict[str, Any]:
        args = json.loads(row["args_json"])
        expires = datetime.fromisoformat(row["requested_at"]) + self._ttl
        return {"id": row["id"], "mission_id": row["mission_id"], "session_id": row["session_id"],
                "thread_id": row["thread_id"], "capability": row["capability"], "args": args,
                "args_preview": _preview(args), "args_digest": row["args_digest"], "rule": row["rule"],
                "reason": row["reason"], "state": row["state"], "requested_at": row["requested_at"],
                "expires_at": expires.isoformat(), "decided_at": row["decided_at"], "outcome": row["outcome"]}

    # ------------------------------------------------------------------ expiry (lazy)
    def expire_due(self) -> int:
        """Mark every pending request older than the TTL as expired. Evaluated lazily on every read/decide."""
        now = self._clock()
        cutoff = (now - self._ttl).isoformat()
        rows = self._db.query("SELECT id, mission_id FROM approvals WHERE state = 'pending' AND requested_at <= ?",
                              (cutoff,))
        n = 0
        for r in rows:
            cur = self._db.execute(
                "UPDATE approvals SET state = 'expired', decided_at = ?, outcome = ? WHERE id = ? AND state = 'pending'",
                (now.isoformat(), "expired: the owner did not decide in time", r["id"]))
            if cur.rowcount == 1:
                n += 1
                self._ledger.append(K.APPROVAL_DENIED, mission_id=r["mission_id"], actor="habitat",
                                    data={"approval_id": r["id"], "expired": True})
        return n

    # ------------------------------------------------------------------
    def request(self, *, mission_id: str, session_id: str, thread_id: str | None, capability: str,
                args: dict[str, Any], rule: str, reason: str) -> dict[str, Any]:
        """Record a pending approval. The same request asked again, in the same mission and conversation, while
        pending is the same approval. The same request from another mission or thread is a separate one."""
        self.expire_due()
        d = request_digest(capability, args)
        row = self._db.one(
            "SELECT * FROM approvals WHERE args_digest = ? AND state = 'pending' AND mission_id = ? "
            "AND COALESCE(thread_id, '') = ? AND rule = ?", (d, mission_id, thread_id or "", rule))
        if row is not None:
            return self._row(row)
        aid = new_id("apr")
        self._db.execute(
            "INSERT INTO approvals(id, mission_id, session_id, thread_id, capability, args_json, args_digest, rule,"
            " reason, state, requested_at) VALUES (?,?,?,?,?,?,?,?,?,'pending',?)",
            (aid, mission_id, session_id, thread_id, capability, canonical_json(args), d, rule, reason,
             self._clock().isoformat()))
        self._ledger.append(K.APPROVAL_REQUESTED, mission_id=mission_id, session_id=session_id, actor="habitat",
                            data={"approval_id": aid, "capability": capability, "rule": rule, "reason": reason,
                                  "args_preview": _preview(args), "thread_id": thread_id})
        return self.get(aid)

    def get(self, approval_id: str) -> dict[str, Any]:
        self.expire_due()
        row = self._db.one("SELECT * FROM approvals WHERE id = ?", (approval_id,))
        if row is None:
            raise NotFound(f"no approval {approval_id}")
        return self._row(row)

    def list(self, *, state: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        self.expire_due()
        if state:
            rows = self._db.query("SELECT * FROM approvals WHERE state = ? ORDER BY requested_at DESC LIMIT ?", (state, limit))
        else:
            rows = self._db.query("SELECT * FROM approvals ORDER BY requested_at DESC LIMIT ?", (limit,))
        return [self._row(r) for r in rows]

    def decide(self, approval_id: str, *, granted: bool) -> dict[str, Any]:
        """The owner's decision. Only a pending, unexpired approval can be decided; deciding twice changes nothing.
        The returned record carries ``decided_now`` — True for exactly one caller, the one whose decision took
        effect (an atomic state transition), so a concurrent double approval executes at most once."""
        current = self.get(approval_id)          # also expires it lazily
        if current["state"] != "pending":
            return {**current, "decided_now": False}
        state = "granted" if granted else "denied"
        cur = self._db.execute("UPDATE approvals SET state = ?, decided_at = ? WHERE id = ? AND state = 'pending'",
                               (state, self._clock().isoformat(), approval_id))
        if cur.rowcount != 1:
            return {**self.get(approval_id), "decided_now": False}
        self._ledger.append(K.APPROVAL_GRANTED if granted else K.APPROVAL_DENIED, mission_id=current["mission_id"],
                            actor="owner", data={"approval_id": approval_id, "capability": current["capability"]})
        return {**self.get(approval_id), "decided_now": True}

    def binding_intact(self, approval: dict[str, Any]) -> bool:
        """The stored capability and arguments still hash to the digest recorded when the request was made."""
        return request_digest(approval["capability"], approval["args"]) == approval["args_digest"]

    def used(self, approval_id: str, *, call_id: str, outcome: str) -> dict[str, Any]:
        """The habitat carried the approved request out (once). Only a granted approval can be used."""
        cur = self._db.execute("UPDATE approvals SET state = 'used', outcome = ? WHERE id = ? AND state = 'granted'",
                               (outcome[:400], approval_id))
        if cur.rowcount == 1:
            self._ledger.append(K.APPROVAL_USED, mission_id=self.get(approval_id)["mission_id"], actor="habitat",
                                data={"approval_id": approval_id, "call_id": call_id, "outcome": outcome[:400]})
        return self.get(approval_id)

    def not_exercised(self, approval_id: str, *, reason: str) -> dict[str, Any]:
        """The owner approved, but the habitat did not carry the request out (the re-check at exercise time
        refused it). The approval is spent: it cannot be exercised later."""
        outcome = f"not carried out: {reason}"[:400]
        cur = self._db.execute(
            "UPDATE approvals SET state = 'not_exercised', outcome = ? WHERE id = ? AND state = 'granted'",
            (outcome, approval_id))
        if cur.rowcount == 1:
            self._ledger.append(K.APPROVAL_USED, mission_id=self.get(approval_id)["mission_id"], actor="habitat",
                                data={"approval_id": approval_id, "call_id": "", "exercised": False,
                                      "outcome": outcome})
        return self.get(approval_id)
