"""The owner's task list, held by the habitat itself.

Habitat-native: there is no external task service behind this organ. Tasks are real, persistent, inspectable
rows in the habitat's own SQLite file.

Understanding a person does not grant authority over them: an inhabitant may add tasks within limits, adjust
due dates, priorities and notes, and mark done what an inhabitant added. Only the owner decides what *they*
have finished or given up, so marking an owner's task done, or dropping any task, is refused with
``needs_owner=True`` so the owner can approve that exact request.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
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

ORGAN = "tasks"
NOTE = "Habitat-native task list."
DEFAULT_MAX_ADDS = 8
RECENT_DONE = 10

_DDL = """
CREATE TABLE IF NOT EXISTS tasks_items (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    due TEXT,
    status TEXT NOT NULL DEFAULT 'open',
    priority INTEGER NOT NULL DEFAULT 2,
    created_by TEXT NOT NULL,
    mission_id TEXT,
    idem_key TEXT UNIQUE,
    args_digest TEXT,
    seed_key TEXT UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    completed_at TEXT
);
CREATE INDEX IF NOT EXISTS tasks_items_mission ON tasks_items(mission_id);
CREATE INDEX IF NOT EXISTS tasks_items_status ON tasks_items(status);
"""

_DUE = {"type": "string", "description": "A date, YYYY-MM-DD."}
_PRIORITY = {"type": "integer", "minimum": 1, "maximum": 3, "description": "1 = most important, 3 = least."}

ADD_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "minLength": 1, "maxLength": 160},
        "notes": {"type": "string", "maxLength": 1000},
        "due": _DUE,
        "priority": _PRIORITY,
    },
    "required": ["title"],
    "additionalProperties": False,
}
UPDATE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "task_id": {"type": "string", "minLength": 1, "maxLength": 64},
        "status": {"type": "string", "enum": ["open", "done", "dropped"],
                   "description": "Only the owner may drop a task or mark an owner's task done."},
        "due": {"type": ["string", "null"], "description": "A date, YYYY-MM-DD, or null to clear it."},
        "priority": _PRIORITY,
        "notes": {"type": "string", "maxLength": 1000},
    },
    "required": ["task_id"],
    "additionalProperties": False,
}
LIST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["open", "done", "dropped", "all"], "description": "Default: open."},
        "due_before": {"type": "string", "description": "Only tasks due before this date (YYYY-MM-DD)."},
    },
    "additionalProperties": False,
}
OWNER_UPDATE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "task_id": {"type": "string", "minLength": 1, "maxLength": 64},
        "title": {"type": "string", "minLength": 1, "maxLength": 160},
        "status": {"type": "string", "enum": ["open", "done", "dropped"]},
        "due": {"type": ["string", "null"]},
        "priority": _PRIORITY,
        "notes": {"type": "string", "maxLength": 1000},
    },
    "required": ["task_id"],
    "additionalProperties": False,
}
COMPLETE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"task_id": {"type": "string", "minLength": 1, "maxLength": 64}},
    "required": ["task_id"],
    "additionalProperties": False,
}


def parse_due(value: str, field: str = "due") -> date:
    """A calendar date ``YYYY-MM-DD`` (a full ISO date-time is accepted and reduced to its date)."""
    try:
        if len(value.strip()) == 10:
            return date.fromisoformat(value.strip())
        return datetime.fromisoformat(value.strip()).date()
    except (ValueError, AttributeError):
        raise ArgError(f"{field} must be a date like 2026-12-03, not {value!r}") from None


def _limits(mission: Mission) -> dict[str, Any]:
    raw = (mission.grant.limits or {}).get(ORGAN) or {}
    return raw if isinstance(raw, dict) else {}


class _Cap:
    domain = ORGAN
    simulated = False

    def __init__(self, name, description, schema, effectful, rule, run):
        self.name = name
        self.description = description
        self.input_schema = schema
        self.effectful = effectful
        self.rule: Callable[[Mission, dict[str, Any]], PolicyDecision | None] = rule
        self._run = run

    async def execute(self, ctx: CapabilityContext, args: dict[str, Any]) -> CapabilityResult:
        started = utcnow()
        try:
            decision = self.rule(ctx.mission, args)
        except Exception as exc:  # a rule must be total; treat a crash as a denial
            decision = deny(f"{ORGAN}.error", f"could not evaluate the request: {exc}")
        refused = enforce_in_execute(ctx, decision)
        if refused is not None:
            receipt = make_receipt(ctx, self.name, args, status="denied", started_at=started,
                                   detail={"rule": refused.rule, "needs_owner": refused.needs_owner})
            return CapabilityResult(ok=False, error=refused.reason, receipt=receipt)
        try:
            content, ref, detail = self._run(ctx, args)
        except (ArgError, LookupError) as exc:
            receipt = make_receipt(ctx, self.name, args, status="failed", started_at=started,
                                   detail={"error": str(exc)[:200]})
            return CapabilityResult(ok=False, error=str(exc), receipt=receipt)
        receipt = make_receipt(ctx, self.name, args, status="completed", started_at=started, result=content,
                               external_ref=ref, detail=detail)
        return CapabilityResult(ok=True, content=content, receipt=receipt)


class TasksOrgan:
    name = ORGAN
    title = "Tasks"
    description = (
        "The owner's task list, kept by the habitat itself. Habitat-native: no external task service is "
        "connected; these tasks are real, persistent state in the habitat's database."
    )
    simulated = False

    def __init__(self, db: Database, ledger: Ledger, *, now: Callable[[], datetime] = utcnow):
        self.db = db
        self.ledger = ledger
        self.now = now
        db.script(_DDL)
        self._caps = self._build_capabilities()

    # ------------------------------------------------------------------ reading
    def _row(self, task_id: str):
        return self.db.one("SELECT * FROM tasks_items WHERE id = ?", (task_id,))

    @staticmethod
    def _task(row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "title": row["title"],
            "notes": row["notes"],
            "due": row["due"],
            "status": row["status"],
            "priority": row["priority"],
            "created_by": row["created_by"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "completed_at": row["completed_at"],
        }

    _OPEN_ORDER = "ORDER BY due IS NULL, due, priority, created_at, id"

    def state(self) -> dict[str, Any]:
        open_rows = self.db.query(f"SELECT * FROM tasks_items WHERE status = 'open' {self._OPEN_ORDER}")
        done_rows = self.db.query(
            "SELECT * FROM tasks_items WHERE status = 'done' ORDER BY completed_at DESC, id LIMIT ?", (RECENT_DONE,))
        return {"tasks": [self._task(r) for r in open_rows] + [self._task(r) for r in done_rows]}

    # ------------------------------------------------------------------ rules (pure)
    def _replay(self, mission: Mission, args: dict[str, Any]):
        return self.db.one("SELECT * FROM tasks_items WHERE mission_id = ? AND args_digest = ?",
                           (mission.id, digest({"capability": "task_add", "args": args})))

    def rule_list(self, mission: Mission, args: dict[str, Any]) -> PolicyDecision | None:
        try:
            validate(LIST_SCHEMA, args)
            if "due_before" in args:
                parse_due(args["due_before"], "due_before")
        except ArgError as exc:
            return deny(f"{ORGAN}.invalid", str(exc))
        return None

    def rule_add(self, mission: Mission, args: dict[str, Any]) -> PolicyDecision | None:
        try:
            validate(ADD_SCHEMA, args)
            if "due" in args:
                parse_due(args["due"])
        except ArgError as exc:
            return deny(f"{ORGAN}.invalid", str(exc))
        if self._replay(mission, args) is not None:
            return None  # same request again: execute returns the task it already created
        max_adds = _limits(mission).get("max_adds", DEFAULT_MAX_ADDS)
        if not isinstance(max_adds, int) or isinstance(max_adds, bool) or max_adds < 0:
            max_adds = DEFAULT_MAX_ADDS
        added = self.db.one("SELECT COUNT(*) AS n FROM tasks_items WHERE mission_id = ?", (mission.id,))["n"]
        if added >= max_adds:
            return deny(f"{ORGAN}.daily_limit", f"this mission has already added {added} tasks, its limit of {max_adds}.")
        return None

    def rule_update(self, mission: Mission, args: dict[str, Any]) -> PolicyDecision | None:
        try:
            validate(UPDATE_SCHEMA, args)
            if args.get("due") is not None:
                parse_due(args["due"])
        except ArgError as exc:
            return deny(f"{ORGAN}.invalid", str(exc))
        if len(args) < 2:
            return deny(f"{ORGAN}.invalid", "nothing to change: give status, due, priority or notes.")
        row = self._row(args["task_id"])
        if row is None:
            return deny(f"{ORGAN}.unknown_task", f"there is no task with id {args['task_id']!r}; list the tasks first.")
        # The owner's own task is theirs to word and schedule, as an owner's fixed calendar event is: changing its
        # notes, due date or priority needs the owner. Restating a value it already has is not a change.
        if row["created_by"] == "owner":
            edits = []
            if "notes" in args and (args["notes"] or "") != (row["notes"] or ""):
                edits.append("its notes")
            if "due" in args:
                new_due = parse_due(args["due"]).isoformat() if args["due"] is not None else None
                if new_due != (row["due"] or None):
                    edits.append("its due date")
            if "priority" in args and args["priority"] != row["priority"]:
                edits.append("its priority")
            if edits:
                return deny(
                    f"{ORGAN}.owner_task",
                    f"'{row['title']}' was put there by the owner; changing {' and '.join(edits)} is the owner's "
                    f"decision. The owner can approve this request.",
                    needs_owner=True,
                )
        status = args.get("status")
        if status is None or status == row["status"]:
            return None
        owner_only = (
            status == "dropped"
            or row["status"] == "dropped"
            or row["created_by"] == "owner"
        )
        if owner_only:
            if status == "dropped":
                what = "dropping a task"
            elif status == "done":
                what = "marking the owner's own task done"
            else:
                what = "reopening a task the owner finished or gave up"
            return deny(
                f"{ORGAN}.owner_task",
                f"'{row['title']}': {what} is the owner's decision; only the owner decides what they have finished "
                f"or given up. The owner can approve this request.",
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

    def _insert(self, *, title: str, notes: str = "", due: date | None = None, priority: int = 2,
                created_by: str, status: str = "open", mission_id: str | None = None, idem_key: str | None = None,
                args_digest: str | None = None, seed_key: str | None = None,
                completed_at: datetime | None = None) -> str:
        task_id = new_id("tsk")
        ts = self.now().isoformat()
        self.db.execute(
            "INSERT INTO tasks_items (id, title, notes, due, status, priority, created_by, mission_id, idem_key, "
            "args_digest, seed_key, created_at, updated_at, completed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (task_id, title, notes, due.isoformat() if due else None, status, priority, created_by, mission_id,
             idem_key, args_digest, seed_key, ts, ts, completed_at.isoformat() if completed_at else None),
        )
        return task_id

    def _apply(self, row, changes: dict[str, Any]) -> dict[str, Any]:
        """Apply field changes; return {field: [old, new]} for what actually changed."""
        diff: dict[str, Any] = {}
        sets: dict[str, Any] = {}
        for key in ("title", "notes", "priority", "due", "status"):
            if key not in changes:
                continue
            new = changes[key]
            if key == "due" and new is not None:
                new = parse_due(new).isoformat()
            if new != row[key]:
                diff[key] = [row[key], new]
                sets[key] = new
        if "status" in sets:
            sets["completed_at"] = self.now().isoformat() if sets["status"] == "done" else None
        if sets:
            sets["updated_at"] = self.now().isoformat()
            cols = ", ".join(f"{k} = ?" for k in sets)
            self.db.execute(f"UPDATE tasks_items SET {cols} WHERE id = ?", (*sets.values(), row["id"]))
        return diff

    def _run_list(self, ctx: CapabilityContext, args: dict[str, Any]):
        validate(LIST_SCHEMA, args)
        status = args.get("status", "open")
        sql, params = "SELECT * FROM tasks_items WHERE 1=1", []
        if status != "all":
            sql += " AND status = ?"
            params.append(status)
        if "due_before" in args:
            sql += " AND due IS NOT NULL AND due < ?"
            params.append(parse_due(args["due_before"], "due_before").isoformat())
        tasks = [self._task(r) for r in self.db.query(f"{sql} {self._OPEN_ORDER}", params)]
        return {"tasks": tasks, "today": self.now().date().isoformat(), "note": NOTE}, None, {"count": len(tasks)}

    def _run_add(self, ctx: CapabilityContext, args: dict[str, Any]):
        validate(ADD_SCHEMA, args)
        actor = f"inhabitant:{ctx.session.id}"
        with self.db.transaction():
            existing = self.db.one("SELECT * FROM tasks_items WHERE idem_key = ?", (ctx.idempotency_key,))
            if existing is None:
                existing = self._replay(ctx.mission, args)
            if existing is not None:
                task = self._task(existing)
                return {"task": task, "replayed": True, "note": NOTE}, task["id"], {"replayed": True}
            task_id = self._insert(
                title=args["title"].strip(), notes=args.get("notes", ""),
                due=parse_due(args["due"]) if "due" in args else None, priority=args.get("priority", 2),
                created_by=actor, mission_id=ctx.mission.id, idem_key=ctx.idempotency_key,
                args_digest=digest({"capability": "task_add", "args": args}),
            )
            task = self._task(self._row(task_id))
        self._emit(actor, "task_added", {"task_id": task_id, "title": task["title"], "due": task["due"]},
                   mission_id=ctx.mission.id, session_id=ctx.session.id)
        return {"task": task, "replayed": False, "note": NOTE}, task_id, {"replayed": False}

    def _run_update(self, ctx: CapabilityContext, args: dict[str, Any]):
        validate(UPDATE_SCHEMA, args)
        actor = f"inhabitant:{ctx.session.id}"
        row = self._row(args["task_id"])
        if row is None:
            raise LookupError(f"there is no task with id {args['task_id']!r}")
        diff = self._apply(row, {k: v for k, v in args.items() if k != "task_id"})
        task = self._task(self._row(row["id"]))
        if diff:
            self._emit(actor, "task_updated", {"task_id": row["id"], "title": row["title"], "changes": diff},
                       mission_id=ctx.mission.id, session_id=ctx.session.id)
        return ({"task": task, "changed": sorted(diff), "note": NOTE}, row["id"], {"changed": sorted(diff)})

    # ------------------------------------------------------------------ capabilities
    def _build_capabilities(self) -> list[_Cap]:
        approval = ("A refusal marked as needing the owner is not final: the owner can approve that exact request, "
                    "so explain it to them rather than trying a workaround.")
        return [
            _Cap("task_list",
                 "List the owner's tasks (default: open ones), optionally only those due before a date. Open tasks "
                 "come sorted by due date then priority. This is the habitat's own task list; no external task "
                 "service is connected.",
                 LIST_SCHEMA, False, self.rule_list, self._run_list),
            _Cap("task_add",
                 "Add a task to the owner's task list: a short title, optional notes, due date (YYYY-MM-DD) and "
                 "priority (1 high to 3 low, default 2). A mission may add only a few tasks (default 8). Repeating "
                 "the same request returns the same task rather than a duplicate.",
                 ADD_SCHEMA, True, self.rule_add, self._run_add),
            _Cap("task_update",
                 "Change the due date, priority or notes of a task an inhabitant added, or mark it done. Changing "
                 "the owner's own task (its notes, due date, priority or status), dropping any task, or reopening "
                 "one the owner finished is refused as needing the owner: the owner's tasks are theirs to word, "
                 "schedule and close. "
                 + approval,
                 UPDATE_SCHEMA, True, self.rule_update, self._run_update),
        ]

    def capabilities(self) -> list[_Cap]:
        return list(self._caps)

    # ------------------------------------------------------------------ owner
    def owner_actions(self) -> dict[str, dict[str, Any]]:
        return {
            "add": {"description": "Add a task.", "args": ADD_SCHEMA},
            "update": {"description": "Change a task: title, notes, due date, priority or status (including "
                                      "dropped).", "args": OWNER_UPDATE_SCHEMA},
            "complete": {"description": "Mark a task done.", "args": COMPLETE_SCHEMA},
        }

    def owner_act(self, action: str, args: dict[str, Any]) -> dict[str, Any]:
        actions = self.owner_actions()
        if action not in actions:
            raise ValueError(f"unknown tasks action {action!r}; expected one of: {', '.join(actions)}")
        try:
            validate(actions[action]["args"], args)
            if action in ("add", "update") and args.get("due") is not None:
                parse_due(args["due"])
        except ArgError as exc:
            raise ValueError(str(exc)) from None
        if action == "add":
            task_id = self._insert(title=args["title"].strip(), notes=args.get("notes", ""),
                                   due=parse_due(args["due"]) if "due" in args else None,
                                   priority=args.get("priority", 2), created_by="owner")
            task = self._task(self._row(task_id))
            self._emit("owner", "task_added", {"task_id": task_id, "title": task["title"], "due": task["due"]})
            return {"task": task}
        row = self._row(args["task_id"])
        if row is None:
            raise ValueError(f"there is no task with id {args['task_id']!r}")
        changes = {"status": "done"} if action == "complete" else {k: v for k, v in args.items() if k != "task_id"}
        if "title" in changes:
            changes["title"] = changes["title"].strip()
        diff = self._apply(row, changes)
        if diff:
            self._emit("owner", "task_updated", {"task_id": row["id"], "title": row["title"], "changes": diff})
        return {"task": self._task(self._row(row["id"]))}

    # ------------------------------------------------------------------ seed
    def seed(self, *, profile: str = "researcher") -> None:
        if profile != "researcher":
            raise ValueError(f"unknown profile {profile!r}")
        if self.db.one("SELECT 1 FROM tasks_items WHERE seed_key IS NOT NULL LIMIT 1") is not None:
            return
        now = self.now()
        today = now.date()

        def due(days: int | None) -> date | None:
            return None if days is None else today + timedelta(days=days)

        items: list[tuple[str, str, str, int | None, int, str]] = [
            ("annotator_sheet", "Send Tomasz the second-annotator spreadsheet", "Before our call.", 2, 1, "open"),
            ("restaurant", "Book the restaurant for Dad's 70th", "Lunch for about ten; somewhere step-free.", 5, 2, "open"),
            ("reviewer2", "Reply to reviewer 2", "Address the sample-size point head on.", 6, 1, "open"),
            ("swim", "Renew swim membership", "", -3, 3, "open"),
            ("backup", "Back up the notebook scans", "Second copy off the laptop.", None, 2, "open"),
            ("related_work", "Draft the related-work paragraph", "", 8, 2, "open"),
            ("library", "Return the inter-library loan", "", 9, 3, "open"),
            ("gift", "Find a present for Dad", "He mentioned a field guide to estuary birds.", 18, 2, "open"),
            ("receipts", "File this month's expense receipts", "", None, 3, "open"),
            ("ethics", "Submit ethics amendment for second annotator", "", -6, 1, "done"),
            ("scanner", "Fix the scanner calibration", "", -2, 2, "done"),
        ]
        with self.db.transaction():
            for i, (key, title, notes, days, prio, status) in enumerate(items):
                done_at = now - timedelta(days=1 + i % 3) if status == "done" else None
                self._insert(title=title, notes=notes, due=due(days), priority=prio, created_by="owner",
                             status=status, seed_key=key, completed_at=done_at)
        self._emit("habitat", "seeded", {"profile": profile, "tasks": len(items)})


def create_tasks(db: Database, ledger: Ledger, *, now: Callable[[], datetime] = utcnow) -> TasksOrgan:
    return TasksOrgan(db, ledger, now=now)


__all__ = ["TasksOrgan", "create_tasks", "parse_due", "NOTE"]
