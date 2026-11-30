"""Read-only Google Calendar and Google Tasks connectors with a local mirror.

EXPERIMENTAL: implemented and tested against recorded response shapes; never run against a live Google account.
The mirror is visible to the owner through the connections API. It is NOT served to inhabitants: wiring it into
the calendar organ under a scoped grant is the next step and is deliberately not done in this version.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import httpx2

from habitat.contracts.events import K
from habitat.store import Database

from .auth import ENV_ID, ENV_SECRET, GoogleAuth, GoogleAuthError

EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
TASKLISTS_URL = "https://tasks.googleapis.com/tasks/v1/users/@me/lists"
TASKS_URL = "https://tasks.googleapis.com/tasks/v1/lists/{list_id}/tasks"
WINDOW_DAYS = 30
MAX_PAGES = 50

REQ_CLIENT = (
    "A Google Cloud OAuth client (type: Desktop app) with the Calendar API and Tasks API enabled, provided as "
    "GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET"
)
REQ_CONSENT = "Run: python -m habitat.google_connect connect --home <home> and consent in your browser"
UNVERIFIED = "implemented and tested against recorded response shapes; never run against a live Google account"

DDL = """
CREATE TABLE IF NOT EXISTS google_events (
    external_id TEXT PRIMARY KEY, title TEXT, start TEXT, end TEXT, all_day INTEGER NOT NULL DEFAULT 0,
    status TEXT, calendar TEXT, fetched_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS google_tasks (
    external_id TEXT PRIMARY KEY, title TEXT, due TEXT, status TEXT, list_name TEXT, fetched_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS google_sync_state (
    kind TEXT PRIMARY KEY, last_sync TEXT, ok INTEGER NOT NULL, reason TEXT, window_start TEXT, window_end TEXT,
    diagnostics INTEGER NOT NULL DEFAULT 0
);
"""


class SyncError(Exception):
    """Non-secret reason a sync failed."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _norm_time(obj: Any) -> tuple[str | None, bool]:
    """Google event time -> (value, all_day). Timed values are normalised to UTC; all-day stays a date."""
    if not isinstance(obj, dict):
        return None, False
    if obj.get("dateTime"):
        dt = datetime.fromisoformat(str(obj["dateTime"]).replace("Z", "+00:00"))
        if dt.tzinfo is None:  # floating time: interpret in the event's declared zone if possible, else UTC
            tz = timezone.utc
            if obj.get("timeZone"):
                try:
                    from zoneinfo import ZoneInfo
                    tz = ZoneInfo(str(obj["timeZone"]))  # type: ignore[assignment]
                except Exception:
                    tz = timezone.utc
            dt = dt.replace(tzinfo=tz)
        return _iso(dt), False
    if obj.get("date"):
        return datetime.strptime(str(obj["date"]), "%Y-%m-%d").date().isoformat(), True
    return None, False


class GoogleBackend:
    """Shared by both connectors: auth, HTTP, mirror tables and sync state."""

    def __init__(self, home: Path, db: Database, ledger: Any, *, auth: GoogleAuth | None = None,
                 http_client: httpx2.Client | None = None, now: Callable[[], datetime] = _now):
        self.home = Path(home)
        self.db = db
        self.ledger = ledger
        self.auth = auth or GoogleAuth.from_env(self.home, http_client=http_client)
        self.now = now
        db.script(DDL)

    def __repr__(self) -> str:
        return f"GoogleBackend(home={self.home!s}, {self.auth!r})"

    # -- HTTP ------------------------------------------------------------------------------------------------
    def _get(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        try:
            bearer = self.auth.access_token()
        except GoogleAuthError as e:
            raise SyncError(str(e)) from None
        for attempt in (0, 1):
            try:
                r = self.auth.http().get(url, params=params, headers={"Authorization": f"Bearer {bearer}"})
            except httpx2.TimeoutException:
                raise SyncError("timed out contacting Google") from None
            except httpx2.HTTPError:
                raise SyncError("could not reach Google") from None
            if r.status_code == 401 and attempt == 0:
                try:
                    bearer = self.auth.refresh()
                except GoogleAuthError as e:
                    raise SyncError(str(e)) from None
                continue
            if r.status_code == 401:
                raise SyncError("Google rejected the access token after a refresh (HTTP 401); reconnect")
            if r.status_code == 403:
                raise SyncError("Google refused access (HTTP 403): check the API is enabled and consent was given")
            if r.status_code == 429:
                raise SyncError("Google rate limit reached (HTTP 429); try again later")
            if r.status_code != 200:
                raise SyncError(f"Google returned HTTP {r.status_code}")
            try:
                body = r.json()
            except ValueError:
                raise SyncError("Google returned a malformed response") from None
            if not isinstance(body, dict):
                raise SyncError("Google returned a malformed response")
            return body
        raise SyncError("unreachable")  # pragma: no cover

    def _pages(self, url: str, params: dict[str, Any]) -> list[Any]:
        items: list[Any] = []
        token: str | None = None
        for _ in range(MAX_PAGES):
            p = dict(params)
            if token:
                p["pageToken"] = token
            body = self._get(url, p)
            got = body.get("items") or []
            if isinstance(got, list):
                items.extend(got)
            token = body.get("nextPageToken")
            if not token:
                break
        return items

    # -- state -----------------------------------------------------------------------------------------------
    def state(self, kind: str) -> dict[str, Any] | None:
        row = self.db.one("SELECT * FROM google_sync_state WHERE kind=?", (kind,))
        return dict(row) if row else None

    def _set_state(self, kind: str, ok: bool, reason: str | None, ws: str | None, we: str | None, diag: int) -> None:
        self.db.execute(
            "INSERT INTO google_sync_state(kind,last_sync,ok,reason,window_start,window_end,diagnostics) "
            "VALUES(?,?,?,?,?,?,?) ON CONFLICT(kind) DO UPDATE SET last_sync=excluded.last_sync, ok=excluded.ok, "
            "reason=excluded.reason, window_start=excluded.window_start, window_end=excluded.window_end, "
            "diagnostics=excluded.diagnostics",
            (kind, _iso(self.now()), int(ok), reason, ws, we, diag),
        )

    def _note(self, message: str, data: dict[str, Any]) -> None:
        if self.ledger is not None:
            self.ledger.append(K.NOTE, actor="owner", data={"message": message, **data})

    # -- sync ------------------------------------------------------------------------------------------------
    def sync_calendar(self) -> dict[str, Any]:
        start = self.now()
        end = start + timedelta(days=WINDOW_DAYS)
        ws, we = _iso(start), _iso(end)
        try:
            raw = self._pages(EVENTS_URL, {"timeMin": ws, "timeMax": we, "singleEvents": "true",
                                           "orderBy": "startTime", "maxResults": 250})
        except SyncError as e:
            self._set_state("calendar", False, str(e), ws, we, 0)
            self._note("google-calendar sync failed", {"connector": "google-calendar", "reason": str(e)})
            raise
        fetched = _iso(self.now())
        seen: set[str] = set()
        diagnostics: list[str] = []
        cancelled = 0
        rows: list[tuple[Any, ...]] = []
        for i, ev in enumerate(raw):
            if not isinstance(ev, dict) or not ev.get("id"):
                diagnostics.append(f"item {i}: no id")
                continue
            if ev.get("status") == "cancelled":
                cancelled += 1
                continue
            try:
                s, all_day = _norm_time(ev.get("start"))
                e, _ = _norm_time(ev.get("end"))
            except (ValueError, TypeError):
                diagnostics.append(f"item {i}: unreadable start/end")
                continue
            if s is None:
                diagnostics.append(f"item {i}: no start")
                continue
            seen.add(str(ev["id"]))
            rows.append((str(ev["id"]), str(ev.get("summary") or "(no title)"), s, e, int(all_day),
                         str(ev.get("status") or "confirmed"), "primary", fetched))
        with self.db.transaction():
            for r in rows:
                self.db.execute(
                    "INSERT INTO google_events(external_id,title,start,end,all_day,status,calendar,fetched_at) "
                    "VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(external_id) DO UPDATE SET title=excluded.title, "
                    "start=excluded.start, end=excluded.end, all_day=excluded.all_day, status=excluded.status, "
                    "calendar=excluded.calendar, fetched_at=excluded.fetched_at", r)
            removed = self._remove_unseen("google_events", seen)
        self._set_state("calendar", True, None, ws, we, len(diagnostics))
        result = {"events": len(seen), "removed": removed, "cancelled_upstream": cancelled,
                  "skipped": len(diagnostics), "window_start": ws, "window_end": we}
        self._note("google-calendar synced", {"connector": "google-calendar", **{k: v for k, v in result.items()}})
        return {**result, "diagnostics": diagnostics}

    def _remove_unseen(self, table: str, seen: set[str]) -> int:
        existing = {r[0] for r in self.db.query(f"SELECT external_id FROM {table}")}
        gone = existing - seen
        for ext in gone:
            self.db.execute(f"DELETE FROM {table} WHERE external_id=?", (ext,))
        return len(gone)

    def sync_tasks(self) -> dict[str, Any]:
        try:
            lists = self._pages(TASKLISTS_URL, {"maxResults": 100})
            per_list: list[tuple[str, list[Any]]] = []
            for tl in lists:
                if not isinstance(tl, dict) or not tl.get("id"):
                    continue
                items = self._pages(TASKS_URL.format(list_id=tl["id"]),
                                    {"maxResults": 100, "showCompleted": "true", "showHidden": "false"})
                per_list.append((str(tl.get("title") or "(untitled list)"), items))
        except SyncError as e:
            self._set_state("tasks", False, str(e), None, None, 0)
            self._note("google-tasks sync failed", {"connector": "google-tasks", "reason": str(e)})
            raise
        fetched = _iso(self.now())
        seen: set[str] = set()
        diagnostics: list[str] = []
        rows: list[tuple[Any, ...]] = []
        for list_name, items in per_list:
            for i, t in enumerate(items):
                if not isinstance(t, dict) or not t.get("id"):
                    diagnostics.append(f"{len(diagnostics)}: item {i} has no id")
                    continue
                if t.get("deleted"):
                    continue
                seen.add(str(t["id"]))
                due = t.get("due")
                rows.append((str(t["id"]), str(t.get("title") or "(no title)"),
                             str(due)[:10] if due else None, str(t.get("status") or "needsAction"),
                             list_name, fetched))
        with self.db.transaction():
            for r in rows:
                self.db.execute(
                    "INSERT INTO google_tasks(external_id,title,due,status,list_name,fetched_at) VALUES(?,?,?,?,?,?) "
                    "ON CONFLICT(external_id) DO UPDATE SET title=excluded.title, due=excluded.due, "
                    "status=excluded.status, list_name=excluded.list_name, fetched_at=excluded.fetched_at", r)
            removed = self._remove_unseen("google_tasks", seen)
        self._set_state("tasks", True, None, None, None, len(diagnostics))
        result = {"tasks": len(seen), "lists": len(per_list), "removed": removed, "skipped": len(diagnostics)}
        self._note("google-tasks synced", {"connector": "google-tasks", **result})
        return {**result, "diagnostics": diagnostics}

    def forget(self, kind: str) -> int:
        table = "google_events" if kind == "calendar" else "google_tasks"
        n = self.db.one(f"SELECT COUNT(*) FROM {table}")[0]
        self.db.execute(f"DELETE FROM {table}")
        self.db.execute("DELETE FROM google_sync_state WHERE kind=?", (kind,))
        self._note(f"google-{kind} mirror forgotten", {"connector": f"google-{kind}", "removed": n})
        return int(n)

    def items(self, kind: str) -> list[dict[str, Any]]:
        if kind == "calendar":
            rows = self.db.query("SELECT * FROM google_events ORDER BY start")
        elif kind == "tasks":
            rows = self.db.query("SELECT * FROM google_tasks ORDER BY due IS NULL, due, title")
        else:
            raise ValueError("kind must be 'calendar' or 'tasks'")
        out = [dict(r) for r in rows]
        for d in out:
            if "all_day" in d:
                d["all_day"] = bool(d["all_day"])
        return out

    def count(self, kind: str) -> int:
        table = "google_events" if kind == "calendar" else "google_tasks"
        return int(self.db.one(f"SELECT COUNT(*) FROM {table}")[0])


class GoogleConnector:
    """Duck-typed connector: ``.name``, ``info()``, ``act(action, args)``, ``items(kind)``."""

    def __init__(self, backend: GoogleBackend, kind: str):
        assert kind in ("calendar", "tasks")
        self.backend = backend
        self.kind = kind
        self.name = f"google-{kind}"

    def __repr__(self) -> str:
        return f"GoogleConnector({self.name})"

    def info(self) -> dict[str, Any]:
        b = self.backend
        st = b.state(self.kind)
        noun = "events" if self.kind == "calendar" else "tasks"
        title = "Google Calendar" if self.kind == "calendar" else "Google Tasks"
        requires: list[str] = []
        if not b.auth.client_configured:
            status = "available"
            requires = [REQ_CLIENT, REQ_CONSENT]
        elif not b.auth.store.present():
            status = "available"
            requires = [REQ_CONSENT]
        elif st and not st["ok"]:
            status = "error"
        else:
            status = "experimental"
        detail: dict[str, Any] = {
            "Verification": UNVERIFIED,
            "Scope": "read-only (" + ("calendar.readonly" if self.kind == "calendar" else "tasks.readonly") + ")",
            f"Mirrored {noun}": b.count(self.kind),
            "Served to inhabitants": "no (owner-visible mirror only)",
        }
        if self.kind == "calendar":
            detail["Window"] = (f"{st['window_start']} to {st['window_end']}" if st and st.get("window_start")
                                else f"next {WINDOW_DAYS} days from each sync")
        if st and st.get("diagnostics"):
            detail["Items skipped at last sync"] = st["diagnostics"]
        if status == "error" and st:
            detail["Last error"] = st["reason"]
        summary = (f"Experimental read-only mirror of your {title} ({noun} only, {UNVERIFIED}). The mirror is "
                   "visible to you; it is not yet served to inhabitants.")
        actions: list[dict[str, Any]] = []
        if b.auth.client_configured and b.auth.store.present():
            actions.append({"name": "sync", "label": f"Sync {noun} from {title}", "args": [], "destructive": False})
        actions.append({"name": "forget", "label": f"Delete the local {noun} mirror", "args": [], "destructive": True})
        return {
            "name": self.name,
            "title": title,
            "territory": self.kind,
            "status": status,
            "access": "read" if status in ("experimental", "error") else "none",
            "summary": summary,
            "detail": detail,
            "requires": requires,
            "last_sync": (st or {}).get("last_sync"),
            "simulated": False,
            "actions": actions,
        }

    def act(self, action: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        b = self.backend
        if action == "sync":
            if not b.auth.client_configured:
                return {"ok": False, "error": f"{ENV_ID} and {ENV_SECRET} are not set"}
            if not b.auth.store.present():
                return {"ok": False, "error": "not connected; " + REQ_CONSENT}
            try:
                res = b.sync_calendar() if self.kind == "calendar" else b.sync_tasks()
            except SyncError as e:
                return {"ok": False, "error": str(e)}
            res.pop("diagnostics", None)
            return {"ok": True, **res}
        if action == "forget":
            return {"ok": True, "removed": b.forget(self.kind)}
        return {"ok": False, "error": f"unknown action {action!r}"}

    def items(self, kind: str | None = None) -> list[dict[str, Any]]:
        return self.backend.items(kind or self.kind)


def connectors(habitat: Any, *, http_client: httpx2.Client | None = None) -> list[GoogleConnector]:
    backend = GoogleBackend(habitat.settings.home, habitat.db, habitat.ledger, http_client=http_client)
    return [GoogleConnector(backend, "calendar"), GoogleConnector(backend, "tasks")]
