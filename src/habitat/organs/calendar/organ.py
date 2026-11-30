"""The owner's calendar, held by the habitat itself.

Habitat-native: there is no external calendar service behind this organ. The events are real, persistent,
inspectable rows in the habitat's own SQLite file; nothing here is a simulation of, or a connection to, any
third-party calendar.

Authority follows one principle: understanding a person does not grant authority over them. An inhabitant may
add to the calendar within limits and may rearrange what inhabitants added or what the owner marked flexible.
Changing or removing anything else the owner put there is refused with ``needs_owner=True`` so that the owner
can approve that exact request.
"""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from typing import Any, Callable

from habitat.contracts import (
    CapabilityContext,
    CapabilityResult,
    K,
    Ledger,
    Mission,
    PolicyDecision,
    digest,
    new_id,
    utcnow,
)
from habitat.store import Database

from ._util import ArgError, deny, enforce_in_execute, make_receipt, validate

ORGAN = "calendar"
NOTE = "Habitat-native calendar; no external calendar is connected."
DEFAULT_HORIZON_DAYS = 60
DEFAULT_MAX_ADDS = 5
MAX_EVENT_HOURS = 24
MAX_LIST_SPAN_DAYS = 62
DEFAULT_LIST_DAYS = 14
OWNER_MAX_EVENT_DAYS = 14

_DDL = """
CREATE TABLE IF NOT EXISTS calendar_events (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    start TEXT NOT NULL,
    end TEXT NOT NULL,
    start_ts REAL NOT NULL,
    end_ts REAL NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    flexible INTEGER NOT NULL DEFAULT 0,
    created_by TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'confirmed',
    cancel_reason TEXT,
    mission_id TEXT,
    idem_key TEXT UNIQUE,
    args_digest TEXT,
    seed_key TEXT UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS calendar_events_span ON calendar_events(start_ts, end_ts);
CREATE INDEX IF NOT EXISTS calendar_events_mission ON calendar_events(mission_id);
"""

_TIME_DESC = "Timezone-aware ISO 8601 date-time, e.g. 2026-12-03T15:00:00+00:00"

ADD_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "minLength": 1, "maxLength": 120},
        "start": {"type": "string", "description": _TIME_DESC},
        "end": {"type": "string", "description": _TIME_DESC},
        "location": {"type": "string", "maxLength": 200},
        "notes": {"type": "string", "maxLength": 1000},
        "flexible": {"type": "boolean", "description": "True if this block may be moved freely later."},
    },
    "required": ["title", "start", "end"],
    "additionalProperties": False,
}
MOVE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "event_id": {"type": "string", "minLength": 1, "maxLength": 64},
        "start": {"type": "string", "description": _TIME_DESC},
        "end": {"type": "string", "description": _TIME_DESC},
    },
    "required": ["event_id", "start", "end"],
    "additionalProperties": False,
}
CANCEL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "event_id": {"type": "string", "minLength": 1, "maxLength": 64},
        "reason": {"type": "string", "minLength": 1, "maxLength": 500},
    },
    "required": ["event_id", "reason"],
    "additionalProperties": False,
}
LIST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "start": {"type": "string", "description": _TIME_DESC + ". Default: now."},
        "end": {"type": "string", "description": _TIME_DESC + ". Default: 14 days after start."},
        "include_cancelled": {"type": "boolean"},
    },
    "additionalProperties": False,
}
SET_FLEXIBLE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "event_id": {"type": "string", "minLength": 1, "maxLength": 64},
        "flexible": {"type": "boolean"},
    },
    "required": ["event_id", "flexible"],
    "additionalProperties": False,
}


class TimeError_(ValueError):
    pass


def parse_time(value: str, field: str) -> datetime:
    """Parse a timezone-aware ISO 8601 date-time. Raises ``TimeError_`` with a plain message."""
    try:
        dt = datetime.fromisoformat(value.strip())
    except (ValueError, AttributeError):
        raise TimeError_(f"{field} is not an ISO 8601 date-time: {value!r}") from None
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise TimeError_(f"{field} must include a timezone offset (e.g. +00:00): {value!r}")
    return dt


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def _limits(mission: Mission) -> dict[str, Any]:
    raw = (mission.grant.limits or {}).get(ORGAN) or {}
    return raw if isinstance(raw, dict) else {}


def _int_limit(limits: dict[str, Any], key: str, default: int) -> int:
    v = limits.get(key, default)
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else default


class _Cap:
    """One calendar capability. ``rule`` is pure; ``execute`` re-checks it and performs the effect."""

    domain = ORGAN
    simulated = False

    def __init__(
        self,
        name: str,
        description: str,
        schema: dict[str, Any],
        effectful: bool,
        rule: Callable[[Mission, dict[str, Any]], PolicyDecision | None],
        run: Callable[[CapabilityContext, dict[str, Any]], tuple[Any, str | None, dict[str, Any]]],
    ):
        self.name = name
        self.description = description
        self.input_schema = schema
        self.effectful = effectful
        self.rule = rule
        self._run = run

    async def execute(self, ctx: CapabilityContext, args: dict[str, Any]) -> CapabilityResult:
        started = utcnow()
        try:
            decision = self.rule(ctx.mission, args)
        except Exception as exc:  # a rule must be total; treat a crash as a denial
            decision = deny(f"{ORGAN}.error", f"could not evaluate the request: {exc}")
        refused = enforce_in_execute(ctx, decision)
        if refused is not None:
            receipt = make_receipt(
                ctx, self.name, args, status="denied", started_at=started,
                detail={"rule": refused.rule, "needs_owner": refused.needs_owner},
            )
            return CapabilityResult(ok=False, error=refused.reason, receipt=receipt)
        try:
            content, ref, detail = self._run(ctx, args)
        except (ArgError, TimeError_, LookupError) as exc:
            receipt = make_receipt(ctx, self.name, args, status="failed", started_at=started, detail={"error": str(exc)[:200]})
            return CapabilityResult(ok=False, error=str(exc), receipt=receipt)
        receipt = make_receipt(
            ctx, self.name, args, status="completed", started_at=started, result=content,
            external_ref=ref, detail=detail,
        )
        return CapabilityResult(ok=True, content=content, receipt=receipt)


class CalendarOrgan:
    name = ORGAN
    title = "Calendar"
    description = (
        "The owner's calendar, kept by the habitat itself. Habitat-native: no external calendar service is "
        "connected; these events are real, persistent state in the habitat's database."
    )
    simulated = False

    def __init__(self, db: Database, ledger: Ledger, *, now: Callable[[], datetime] = utcnow,
                 horizon_days: int = DEFAULT_HORIZON_DAYS):
        self.db = db
        self.ledger = ledger
        self.now = now
        self.horizon_days = horizon_days
        db.script(_DDL)
        self._caps = self._build_capabilities()

    # ------------------------------------------------------------------ reading
    def _row(self, event_id: str):
        return self.db.one("SELECT * FROM calendar_events WHERE id = ?", (event_id,))

    @staticmethod
    def _event(row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "title": row["title"],
            "start": row["start"],
            "end": row["end"],
            "location": row["location"],
            "notes": row["notes"],
            "flexible": bool(row["flexible"]),
            "created_by": row["created_by"],
            "status": row["status"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _between(self, start: datetime, end: datetime, *, include_cancelled: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT * FROM calendar_events WHERE start_ts < ? AND end_ts > ?"
        if not include_cancelled:
            sql += " AND status = 'confirmed'"
        rows = self.db.query(sql + " ORDER BY start_ts, end_ts, id", (end.timestamp(), start.timestamp()))
        return [self._event(r) for r in rows]

    def _conflicts(self, start: datetime, end: datetime, *, exclude: str | None = None):
        """Confirmed events overlapping [start, end). Touching intervals do not overlap."""
        rows = self.db.query(
            "SELECT * FROM calendar_events WHERE status = 'confirmed' AND start_ts < ? AND end_ts > ? "
            "ORDER BY start_ts, id",
            (end.timestamp(), start.timestamp()),
        )
        return [r for r in rows if r["id"] != exclude]

    def state(self) -> dict[str, Any]:
        now = self.now()
        rows = self.db.query(
            "SELECT * FROM calendar_events WHERE status = 'confirmed' AND end_ts >= ? AND start_ts <= ? "
            "ORDER BY start_ts, end_ts, id",
            ((now - timedelta(days=7)).timestamp(), (now + timedelta(days=self.horizon_days)).timestamp()),
        )
        return {"events": [self._event(r) for r in rows], "horizon_days": self.horizon_days, "now": _iso(now)}

    # ------------------------------------------------------------------ rules (pure)
    def _time_check(self, args: dict[str, Any], *, max_hours: float = MAX_EVENT_HOURS) -> tuple[datetime, datetime] | PolicyDecision:
        try:
            start = parse_time(args["start"], "start")
            end = parse_time(args["end"], "end")
        except TimeError_ as exc:
            return deny(f"{ORGAN}.invalid_time", str(exc))
        if end <= start:
            return deny(f"{ORGAN}.invalid_time", "end must be after start.")
        if end - start > timedelta(hours=max_hours):
            return deny(f"{ORGAN}.invalid_time", f"an event may last at most {max_hours:g} hours.")
        return start, end

    def _horizon_check(self, mission: Mission, start: datetime) -> PolicyDecision | None:
        now = self.now()
        horizon = _int_limit(_limits(mission), "horizon_days", DEFAULT_HORIZON_DAYS)
        if start < now:
            return deny(f"{ORGAN}.horizon", "the start time is in the past; choose a time from now on.")
        if start > now + timedelta(days=horizon):
            return deny(f"{ORGAN}.horizon", f"the start time is more than {horizon} days ahead, beyond what this mission may schedule.")
        return None

    @staticmethod
    def _when(row) -> str:
        return f"{row['start']} to {row['end']}"

    def _conflict_check(self, start: datetime, end: datetime, *, exclude: str | None = None):
        rows = self._conflicts(start, end, exclude=exclude)
        fixed = [r for r in rows if not r["flexible"]]
        if fixed:
            r = fixed[0]
            return deny(
                f"{ORGAN}.conflict",
                f"this overlaps '{r['title']}' ({self._when(r)}), which is not flexible. Choose a time that does "
                f"not overlap it, or the owner can approve the overlap.",
                needs_owner=True,
            ), []
        return None, [r for r in rows if r["flexible"]]

    def _replay(self, mission: Mission, capability: str, args: dict[str, Any]):
        return self.db.one(
            "SELECT * FROM calendar_events WHERE mission_id = ? AND args_digest = ?",
            (mission.id, digest({"capability": capability, "args": args})),
        )

    def rule_list(self, mission: Mission, args: dict[str, Any]) -> PolicyDecision | None:
        try:
            validate(LIST_SCHEMA, args)
            self._list_window(args)
        except (ArgError, TimeError_) as exc:
            return deny(f"{ORGAN}.invalid_time" if isinstance(exc, TimeError_) else f"{ORGAN}.invalid", str(exc))
        return None

    def rule_add(self, mission: Mission, args: dict[str, Any]) -> PolicyDecision | None:
        try:
            validate(ADD_SCHEMA, args)
        except ArgError as exc:
            return deny(f"{ORGAN}.invalid", str(exc))
        if self._replay(mission, "calendar_add", args) is not None:
            return None  # the same request again: execute returns the event it already created
        t = self._time_check(args)
        if isinstance(t, PolicyDecision):
            return t
        start, end = t
        if (d := self._horizon_check(mission, start)) is not None:
            return d
        max_adds = _int_limit(_limits(mission), "max_adds", DEFAULT_MAX_ADDS)
        added = self.db.one("SELECT COUNT(*) AS n FROM calendar_events WHERE mission_id = ?", (mission.id,))["n"]
        if added >= max_adds:
            return deny(f"{ORGAN}.daily_limit", f"this mission has already added {added} events, its limit of {max_adds}.")
        conflict, _ = self._conflict_check(start, end)
        return conflict

    def rule_move(self, mission: Mission, args: dict[str, Any]) -> PolicyDecision | None:
        try:
            validate(MOVE_SCHEMA, args)
        except ArgError as exc:
            return deny(f"{ORGAN}.invalid", str(exc))
        row = self._row(args["event_id"])
        if row is None:
            return deny(f"{ORGAN}.unknown_event", f"there is no event with id {args['event_id']!r}; list the calendar first.")
        if row["status"] != "confirmed":
            return deny(f"{ORGAN}.cancelled_event", f"'{row['title']}' is cancelled and cannot be moved.")
        t = self._time_check(args)
        if isinstance(t, PolicyDecision):
            return t
        start, end = t
        if row["start_ts"] == start.timestamp() and row["end_ts"] == end.timestamp():
            return None  # already there: nothing would change
        if (d := self._horizon_check(mission, start)) is not None:
            return d
        conflict, _ = self._conflict_check(start, end, exclude=row["id"])
        if row["created_by"] == "owner" and not row["flexible"]:
            if conflict is not None:
                # Both objections, under their own rule: an approval of the owner_event objection alone must not
                # cover an overlap the owner was never told about (approvals bind to one rule identifier).
                return deny(
                    f"{ORGAN}.owner_event_conflict",
                    f"'{row['title']}' ({self._when(row)}) was put there by the owner and is not flexible, and the "
                    f"new time also overlaps a fixed event: {conflict.reason} The owner can approve this request.",
                    needs_owner=True,
                )
            return deny(
                f"{ORGAN}.owner_event",
                f"'{row['title']}' ({self._when(row)}) was put there by the owner and is not flexible; only the "
                f"owner can move it. The owner can approve this request.",
                needs_owner=True,
            )
        return conflict

    def rule_cancel(self, mission: Mission, args: dict[str, Any]) -> PolicyDecision | None:
        try:
            validate(CANCEL_SCHEMA, args)
        except ArgError as exc:
            return deny(f"{ORGAN}.invalid", str(exc))
        row = self._row(args["event_id"])
        if row is None:
            return deny(f"{ORGAN}.unknown_event", f"there is no event with id {args['event_id']!r}; list the calendar first.")
        if row["created_by"] == "owner":
            return deny(
                f"{ORGAN}.owner_event",
                f"'{row['title']}' ({self._when(row)}) was put there by the owner; only the owner can cancel it. "
                f"The owner can approve this request.",
                needs_owner=True,
            )
        return None

    # ------------------------------------------------------------------ effects
    def _emit(self, actor: str, change: str, detail: dict[str, Any], *, mission_id: str | None = None,
              session_id: str | None = None) -> None:
        self.ledger.append(
            K.WORLD_CHANGED, mission_id=mission_id, session_id=session_id, actor=actor,
            data={"organ": ORGAN, "change": change, "detail": detail, "simulated": False},
        )

    def _insert(self, *, title: str, start: datetime, end: datetime, location: str, notes: str, flexible: bool,
                created_by: str, mission_id: str | None = None, idem_key: str | None = None,
                args_digest: str | None = None, seed_key: str | None = None, status: str = "confirmed") -> str:
        event_id = new_id("evt")
        ts = _iso(self.now())
        self.db.execute(
            "INSERT INTO calendar_events (id, title, start, end, start_ts, end_ts, location, notes, flexible, "
            "created_by, status, mission_id, idem_key, args_digest, seed_key, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (event_id, title, _iso(start), _iso(end), start.timestamp(), end.timestamp(), location, notes,
             int(flexible), created_by, status, mission_id, idem_key, args_digest, seed_key, ts, ts),
        )
        return event_id

    def _set_times(self, event_id: str, start: datetime, end: datetime) -> None:
        self.db.execute(
            "UPDATE calendar_events SET start = ?, end = ?, start_ts = ?, end_ts = ?, updated_at = ? WHERE id = ?",
            (_iso(start), _iso(end), start.timestamp(), end.timestamp(), _iso(self.now()), event_id),
        )

    def _set_cancelled(self, event_id: str, reason: str) -> None:
        self.db.execute(
            "UPDATE calendar_events SET status = 'cancelled', cancel_reason = ?, updated_at = ? WHERE id = ?",
            (reason, _iso(self.now()), event_id),
        )

    @staticmethod
    def _brief(row_or_event) -> dict[str, Any]:
        return {"id": row_or_event["id"], "title": row_or_event["title"], "start": row_or_event["start"], "end": row_or_event["end"]}

    def _list_window(self, args: dict[str, Any]) -> tuple[datetime, datetime]:
        now = self.now()
        start = parse_time(args["start"], "start") if "start" in args else now
        end = parse_time(args["end"], "end") if "end" in args else start + timedelta(days=DEFAULT_LIST_DAYS)
        if end <= start:
            raise TimeError_("end must be after start.")
        if end - start > timedelta(days=MAX_LIST_SPAN_DAYS):
            raise TimeError_(f"the window may span at most {MAX_LIST_SPAN_DAYS} days.")
        return start, end

    def _run_list(self, ctx: CapabilityContext, args: dict[str, Any]):
        validate(LIST_SCHEMA, args)
        start, end = self._list_window(args)
        events = self._between(start, end, include_cancelled=bool(args.get("include_cancelled")))
        content = {"events": events, "now": _iso(self.now()), "note": NOTE}
        return content, None, {"count": len(events)}

    def _run_add(self, ctx: CapabilityContext, args: dict[str, Any]):
        validate(ADD_SCHEMA, args)
        actor = f"inhabitant:{ctx.session.id}"
        with self.db.transaction():
            existing = self.db.one("SELECT * FROM calendar_events WHERE idem_key = ?", (ctx.idempotency_key,))
            if existing is None:
                existing = self._replay(ctx.mission, "calendar_add", args)
            if existing is not None:
                event = self._event(existing)
                return ({"event": event, "replayed": True, "overlaps_flexible": [], "note": NOTE},
                        event["id"], {"replayed": True})
            start, end = parse_time(args["start"], "start"), parse_time(args["end"], "end")
            _, flex = self._conflict_check(start, end)
            event_id = self._insert(
                title=args["title"].strip(), start=start, end=end, location=args.get("location", ""),
                notes=args.get("notes", ""), flexible=bool(args.get("flexible", False)), created_by=actor,
                mission_id=ctx.mission.id, idem_key=ctx.idempotency_key,
                args_digest=digest({"capability": "calendar_add", "args": args}),
            )
            event = self._event(self._row(event_id))
        overlaps = [self._brief(r) for r in flex]
        self._emit(actor, "event_added", {"event_id": event_id, "title": event["title"], "start": event["start"],
                                          "end": event["end"]},
                   mission_id=ctx.mission.id, session_id=ctx.session.id)
        content: dict[str, Any] = {"event": event, "replayed": False, "overlaps_flexible": overlaps, "note": NOTE}
        if overlaps:
            content["overlap_note"] = "This overlaps flexible block(s) the owner may rearrange: " + ", ".join(
                f"'{o['title']}'" for o in overlaps)
        return content, event_id, {"overlaps_flexible": len(overlaps)}

    def _run_move(self, ctx: CapabilityContext, args: dict[str, Any]):
        validate(MOVE_SCHEMA, args)
        actor = f"inhabitant:{ctx.session.id}"
        row = self._row(args["event_id"])
        if row is None:
            raise LookupError(f"there is no event with id {args['event_id']!r}")
        start, end = parse_time(args["start"], "start"), parse_time(args["end"], "end")
        if row["start_ts"] == start.timestamp() and row["end_ts"] == end.timestamp():
            return {"event": self._event(row), "changed": False, "note": NOTE}, row["id"], {"changed": False}
        _, flex = self._conflict_check(start, end, exclude=row["id"])
        self._set_times(row["id"], start, end)
        event = self._event(self._row(row["id"]))
        self._emit(actor, "event_moved", {"event_id": row["id"], "title": row["title"], "from": row["start"],
                                          "to": event["start"]},
                   mission_id=ctx.mission.id, session_id=ctx.session.id)
        overlaps = [self._brief(r) for r in flex]
        return ({"event": event, "changed": True, "overlaps_flexible": overlaps, "note": NOTE},
                row["id"], {"changed": True})

    def _run_cancel(self, ctx: CapabilityContext, args: dict[str, Any]):
        validate(CANCEL_SCHEMA, args)
        actor = f"inhabitant:{ctx.session.id}"
        row = self._row(args["event_id"])
        if row is None:
            raise LookupError(f"there is no event with id {args['event_id']!r}")
        if row["status"] == "cancelled":
            return {"event": self._event(row), "changed": False, "note": NOTE}, row["id"], {"changed": False}
        self._set_cancelled(row["id"], args["reason"])
        event = self._event(self._row(row["id"]))
        self._emit(actor, "event_cancelled", {"event_id": row["id"], "title": row["title"], "start": row["start"]},
                   mission_id=ctx.mission.id, session_id=ctx.session.id)
        return {"event": event, "changed": True, "note": NOTE}, row["id"], {"changed": True}

    # ------------------------------------------------------------------ capabilities
    def _build_capabilities(self) -> list[_Cap]:
        approval = ("A refusal marked as needing the owner is not final: the owner can approve that exact request, "
                    "so explain it to them rather than trying a workaround.")
        return [
            _Cap(
                "calendar_list",
                "List the owner's calendar events between two times (default: now to 14 days ahead; at most 62 "
                "days). Use it before adding or moving anything, to see what is fixed and what is flexible. "
                "Cancelled events are left out unless include_cancelled is true. This is the habitat's own "
                "calendar; no external calendar is connected.",
                LIST_SCHEMA, False, self.rule_list, self._run_list,
            ),
            _Cap(
                "calendar_add",
                "Add an event to the owner's calendar. Times must be timezone-aware ISO 8601, the event at most 24 "
                "hours long, starting from now and within the mission's horizon (default 60 days). A mission may "
                "add only a few events (default 5). Overlapping a flexible block is allowed and reported; "
                "overlapping a fixed (non-flexible) event is refused as needing the owner. Repeating the same "
                "request returns the same event rather than a duplicate. " + approval,
                ADD_SCHEMA, True, self.rule_add, self._run_add,
            ),
            _Cap(
                "calendar_move",
                "Move an event to a new start and end. You may move events an inhabitant created and events the "
                "owner marked flexible. Moving a fixed event the owner created, or moving anything onto a fixed "
                "event, is refused as needing the owner. " + approval,
                MOVE_SCHEMA, True, self.rule_move, self._run_move,
            ),
            _Cap(
                "calendar_cancel",
                "Cancel an event an inhabitant created, giving a reason. Nothing is deleted: the event is marked "
                "cancelled. Cancelling anything the owner created is refused as needing the owner. " + approval,
                CANCEL_SCHEMA, True, self.rule_cancel, self._run_cancel,
            ),
        ]

    def capabilities(self) -> list[_Cap]:
        return list(self._caps)

    # ------------------------------------------------------------------ owner
    def owner_actions(self) -> dict[str, dict[str, Any]]:
        return {
            "add": {"description": "Add an event to your calendar.", "args": ADD_SCHEMA},
            "move": {"description": "Move an event to a new time.", "args": MOVE_SCHEMA},
            "cancel": {"description": "Cancel an event (it is kept, marked cancelled).", "args": {
                **CANCEL_SCHEMA, "required": ["event_id"]}},
            "set_flexible": {"description": "Mark an event flexible (inhabitants may move it) or fixed.",
                             "args": SET_FLEXIBLE_SCHEMA},
        }

    def _owner_times(self, args: dict[str, Any]) -> tuple[datetime, datetime]:
        t = self._time_check(args, max_hours=OWNER_MAX_EVENT_DAYS * 24)
        if isinstance(t, PolicyDecision):
            raise ValueError(t.reason)
        return t

    def owner_act(self, action: str, args: dict[str, Any]) -> dict[str, Any]:
        actions = self.owner_actions()
        if action not in actions:
            raise ValueError(f"unknown calendar action {action!r}; expected one of: {', '.join(actions)}")
        try:
            validate(actions[action]["args"], args)
        except ArgError as exc:
            raise ValueError(str(exc)) from None
        if action == "add":
            start, end = self._owner_times(args)
            event_id = self._insert(
                title=args["title"].strip(), start=start, end=end, location=args.get("location", ""),
                notes=args.get("notes", ""), flexible=bool(args.get("flexible", False)), created_by="owner",
            )
            event = self._event(self._row(event_id))
            self._emit("owner", "event_added", {"event_id": event_id, "title": event["title"], "start": event["start"],
                                                "end": event["end"]})
            return {"event": event}
        row = self._row(args["event_id"])
        if row is None:
            raise ValueError(f"there is no event with id {args['event_id']!r}")
        if action == "move":
            start, end = self._owner_times(args)
            self._set_times(row["id"], start, end)
            self._emit("owner", "event_moved", {"event_id": row["id"], "title": row["title"], "from": row["start"],
                                                "to": _iso(start)})
        elif action == "cancel":
            if row["status"] == "cancelled":
                return {"event": self._event(row)}
            self._set_cancelled(row["id"], args.get("reason", "cancelled by the owner"))
            self._emit("owner", "event_cancelled", {"event_id": row["id"], "title": row["title"], "start": row["start"]})
        elif action == "set_flexible":
            self.db.execute("UPDATE calendar_events SET flexible = ?, updated_at = ? WHERE id = ?",
                            (int(args["flexible"]), _iso(self.now()), row["id"]))
            self._emit("owner", "event_flexibility_set", {"event_id": row["id"], "title": row["title"],
                                                          "flexible": bool(args["flexible"])})
        return {"event": self._event(self._row(row["id"]))}

    # ------------------------------------------------------------------ seed
    def seed(self, *, profile: str = "researcher") -> None:
        if profile != "researcher":
            raise ValueError(f"unknown profile {profile!r}")
        if self.db.one("SELECT 1 FROM calendar_events WHERE seed_key IS NOT NULL LIMIT 1") is not None:
            return
        now = self.now()
        tz = now.tzinfo or timezone.utc
        today = now.date()

        def at(days: int, hh: int, mm: int = 0) -> datetime:
            return datetime.combine(today + timedelta(days=days), time(hh, mm), tz)

        items: list[tuple[str, str, datetime, datetime, str, str, bool, str]] = [
            ("deadline", "Workshop paper deadline (submission closes)", at(11, 17), at(11, 18), "",
             "Small-collection retrieval workshop. Camera-ready not needed yet.", False, "confirmed"),
            ("tomasz", "Call with Tomasz Wren-Okafor", at(2, 15), at(2, 16), "Video call",
             "Second-annotator agreement numbers; who writes the method section.", False, "confirmed"),
            ("ansel70", "Dad's 70th birthday lunch (Ansel)", at(21, 12, 30), at(21, 15), "To be booked",
             "Whole family. Restaurant still to book.", False, "confirmed"),
            ("dentist", "Dentist", at(4, 9, 30), at(4, 10, 15), "Harbour Street practice", "Check-up.", False,
             "confirmed"),
            ("deep1", "Deep work: annotation pass", at(1, 9), at(1, 12), "", "Marsh notebooks, batch 3.", True,
             "confirmed"),
            ("deep2", "Deep work: annotation pass", at(3, 21, 15), at(3, 22, 45), "", "Evening session.", True,
             "confirmed"),
            ("read1", "Read: reviewer comments", at(5, 21, 30), at(5, 22, 30), "", "Reviewer 2 especially.", True,
             "confirmed"),
            ("walk1", "Marsh walk", at(6, 7), at(6, 8, 30), "The salt marsh path", "", True, "confirmed"),
            ("deep3", "Deep work: annotation pass", at(6, 14), at(6, 17), "", "", True, "confirmed"),
        ]
        # Weekly Thursday 18:30 swim: four occurrences starting with the first Thursday on or after a week ago;
        # the last two are cancelled.
        first = today - timedelta(days=7)
        first += timedelta(days=(3 - first.weekday()) % 7)
        for i in range(4):
            d = (first + timedelta(days=7 * i) - today).days
            items.append((f"swim{i}", "Swim (lane session)", at(d, 18, 30), at(d, 19, 30), "Municipal pool", "",
                          False, "cancelled" if i >= 2 else "confirmed"))
        with self.db.transaction():
            for key, title, start, end, loc, notes, flex, status in items:
                if self.db.one("SELECT 1 FROM calendar_events WHERE seed_key = ?", (key,)):
                    continue
                self._insert(title=title, start=start, end=end, location=loc, notes=notes, flexible=flex,
                             created_by="owner", seed_key=key, status=status)
        self._emit("habitat", "seeded", {"profile": profile, "events": len(items)})


def create_calendar(db: Database, ledger: Ledger, *, now: Callable[[], datetime] = utcnow) -> CalendarOrgan:
    return CalendarOrgan(db, ledger, now=now)


__all__ = ["CalendarOrgan", "create_calendar", "parse_time", "NOTE"]
