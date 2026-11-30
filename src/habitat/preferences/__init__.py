"""Owner preferences for the habitat's proactivity: on/off, quiet hours, a daily limit, snooze.

Proactivity means work the habitat starts on its own (a detector fires while the supervisor polls). It does
not cover a file the owner drops in the inbox, a conversation turn, or the owner pressing "Run now".

``attach(habitat)`` installs a :class:`Proactivity` gate as ``habitat.proactivity``; ``Habitat.detect``
consults it for unprompted evaluation only. A suppressed trigger keeps its dedupe key unconsumed, so it can
still fire once the restriction lifts (if its detector still reports it). One ledger note is written per
reason per local day, not one per poll.

Defaults: enabled, quiet hours 22:00-07:00 local time, at most 3 unprompted missions per local day, no
snooze. A habitat started at night therefore starts nothing on its own until 07:00; ``GET /api/settings``
reports ``today.quiet_now`` and the ledger note says so, and "Run now" still works.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, time
from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from habitat.contracts import K
from habitat.store import Database

DEFAULTS: dict[str, Any] = {
    "enabled": True,
    "quiet_hours": {"start": "22:00", "end": "07:00"},
    "max_unprompted_per_day": 3,
    "snooze_until": None,
}
MAX_LIMIT = 24
_HHMM = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")

_DDL = """
CREATE TABLE IF NOT EXISTS pref_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS pref_unprompted (mission_id TEXT PRIMARY KEY, local_day TEXT NOT NULL, responsibility TEXT);
CREATE TABLE IF NOT EXISTS pref_suppressed (local_day TEXT NOT NULL, reason TEXT NOT NULL, PRIMARY KEY (local_day, reason));
"""

REASONS = {
    "disabled": "proactivity is switched off by the owner",
    "snoozed": "proactivity is snoozed by the owner",
    "quiet_hours": "it is within the owner's quiet hours",
    "daily_limit": "today's limit of unprompted missions is reached",
}


class SettingsError(ValueError):
    pass


def _local(now: datetime) -> datetime:
    return now.astimezone() if now.tzinfo else now


def _parse_hhmm(value: str) -> time:
    h, m = value.split(":")
    return time(int(h), int(m))


def in_window(t: time, start: time, end: time) -> bool:
    """True when ``t`` lies in [start, end); the window may wrap midnight. start == end means no window."""
    if start == end:
        return False
    if start < end:
        return start <= t < end
    return t >= start or t < end


def _parse_iso(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.astimezone()


def validate(patch: dict[str, Any]) -> dict[str, Any]:
    """Return the validated subset of ``patch``; raise SettingsError on anything malformed or unknown."""
    if not isinstance(patch, dict):
        raise SettingsError("body must be a JSON object")
    unknown = set(patch) - set(DEFAULTS)
    if unknown:
        raise SettingsError(f"unknown setting(s): {', '.join(sorted(unknown))}")
    out: dict[str, Any] = {}
    if "enabled" in patch:
        if not isinstance(patch["enabled"], bool):
            raise SettingsError("enabled must be true or false")
        out["enabled"] = patch["enabled"]
    if "quiet_hours" in patch:
        q = patch["quiet_hours"]
        if not isinstance(q, dict) or set(q) - {"start", "end"}:
            raise SettingsError("quiet_hours must be an object with start and end (HH:MM)")
        for k in ("start", "end"):
            if k in q and (not isinstance(q[k], str) or not _HHMM.match(q[k])):
                raise SettingsError(f"quiet_hours.{k} must be HH:MM (24-hour)")
        out["quiet_hours"] = q
    if "max_unprompted_per_day" in patch:
        n = patch["max_unprompted_per_day"]
        if isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= MAX_LIMIT:
            raise SettingsError(f"max_unprompted_per_day must be an integer from 0 to {MAX_LIMIT}")
        out["max_unprompted_per_day"] = n
    if "snooze_until" in patch:
        v = patch["snooze_until"]
        if v is None:
            out["snooze_until"] = None
        else:
            if not isinstance(v, str):
                raise SettingsError("snooze_until must be an ISO 8601 date-time or null")
            try:
                out["snooze_until"] = _parse_iso(v).isoformat()
            except ValueError:
                raise SettingsError("snooze_until must be an ISO 8601 date-time or null") from None
    return out


class Proactivity:
    """The gate ``Habitat.detect`` consults before creating an unprompted mission."""

    def __init__(self, db: Database, ledger: Any, *, clock=None):
        self.db = db
        self.ledger = ledger
        self.clock = clock or (lambda: datetime.now().astimezone())
        db.script(_DDL)

    # ------------------------------------------------------------------ settings
    def settings(self) -> dict[str, Any]:
        out = json.loads(json.dumps(DEFAULTS))
        for row in self.db.query("SELECT key, value FROM pref_settings"):
            if row["key"] in out:
                out[row["key"]] = json.loads(row["value"])
        return out

    def update(self, patch: dict[str, Any], *, actor: str = "owner") -> dict[str, Any]:
        clean = validate(patch)
        before = self.settings()
        if "quiet_hours" in clean:
            clean["quiet_hours"] = {**before["quiet_hours"], **clean["quiet_hours"]}
        changed = {k: {"from": before[k], "to": v} for k, v in clean.items() if before[k] != v}
        for k, v in clean.items():
            self.db.execute("INSERT INTO pref_settings(key, value) VALUES (?, ?) "
                            "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (k, json.dumps(v)))
        if changed:
            summary = "; ".join(f"{k}: {c['from']!r} -> {c['to']!r}" for k, c in changed.items())
            self.ledger.append(K.NOTE, actor=actor, data={"message": f"proactivity preferences changed ({summary})",
                                                          "preferences": changed})
        return self.view()

    # ------------------------------------------------------------------ enforcement
    def unprompted_today(self, now: datetime) -> int:
        day = _local(now).date().isoformat()
        row = self.db.one("SELECT COUNT(*) AS n FROM pref_unprompted WHERE local_day = ?", (day,))
        return int(row["n"]) if row else 0

    def quiet_now(self, now: datetime, settings: dict[str, Any] | None = None) -> bool:
        s = settings or self.settings()
        q = s["quiet_hours"]
        return in_window(_local(now).time(), _parse_hhmm(q["start"]), _parse_hhmm(q["end"]))

    def blocked(self, now: datetime) -> str | None:
        """The reason an unprompted mission may not start now, or None."""
        s = self.settings()
        if not s["enabled"]:
            return "disabled"
        if s["snooze_until"] and now < _parse_iso(s["snooze_until"]):
            return "snoozed"
        if self.quiet_now(now, s):
            return "quiet_hours"
        if self.unprompted_today(now) >= s["max_unprompted_per_day"]:
            return "daily_limit"
        return None

    def suppressed(self, reason: str, now: datetime, *, responsibility: str, dedupe_key: str) -> None:
        """Record a suppression: one ledger note per reason per local day."""
        day = _local(now).date().isoformat()
        if self.db.one("SELECT 1 FROM pref_suppressed WHERE local_day = ? AND reason = ?", (day, reason)):
            return
        self.db.execute("INSERT OR IGNORE INTO pref_suppressed(local_day, reason) VALUES (?, ?)", (day, reason))
        self.ledger.append(K.NOTE, data={
            "message": f"held back unprompted work for '{responsibility}' because {REASONS.get(reason, reason)}; "
                       "it can still start once that lifts, and 'Run now' is not affected",
            "proactivity_suppressed": reason, "responsibility": responsibility, "dedupe_key": dedupe_key,
            "local_day": day})

    def record(self, mission_id: str, now: datetime, *, responsibility: str) -> None:
        self.db.execute("INSERT OR IGNORE INTO pref_unprompted(mission_id, local_day, responsibility) VALUES (?,?,?)",
                        (mission_id, _local(now).date().isoformat(), responsibility))

    # ------------------------------------------------------------------ view
    def view(self, now: datetime | None = None) -> dict[str, Any]:
        now = now or self.clock()
        s = self.settings()
        used = self.unprompted_today(now)
        return {"proactivity": {**s, "today": {"unprompted": used,
                                               "remaining": max(0, s["max_unprompted_per_day"] - used),
                                               "quiet_now": self.quiet_now(now, s),
                                               "blocked_by": self.blocked(now)}}}


def attach(habitat: Any) -> Proactivity:
    gate = Proactivity(habitat.db, habitat.ledger)
    habitat.proactivity = gate
    return gate


def create_routes(habitat: Any) -> list[Route]:
    gate: Proactivity = getattr(habitat, "proactivity", None) or attach(habitat)

    async def get_settings(request: Request) -> JSONResponse:
        return JSONResponse(gate.view())

    async def post_proactivity(request: Request) -> JSONResponse:
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"error": "body must be JSON"}, status_code=400)
        try:
            return JSONResponse(gate.update(body, actor="owner"))
        except SettingsError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

    return [Route("/api/settings", get_settings, methods=["GET"]),
            Route("/api/settings/proactivity", post_proactivity, methods=["POST"])]
