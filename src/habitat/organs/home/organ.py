"""Home organ: a stateful simulation of a flat. Not hardware, not an integration with any product.

State lives in SQLite. Time-dependent readings (room temperature) are advanced lazily from the injected clock
whenever state is read or changed; there is no background thread.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, tzinfo
from typing import Any, Callable

from habitat.contracts import K, utcnow
from habitat.store import Database

NOTE = "This is a stateful simulation of a home. No real devices are connected."
CHANGED_NOTE = "Simulated device state changed."
STEP = timedelta(minutes=10)
DRIFT_FRACTION = 0.1          # of the gap to the goal temperature, per elapsed 10 minutes
SOURCES = ("off", "rain", "brown_noise", "radio")
THERMOSTAT_MODES = ("heat", "off")
DEFAULT_THERMOSTAT_RANGE = (17.0, 22.0)

# kind -> setting -> spec. type: bool | int | number | enum | readonly
SETTINGS: dict[str, dict[str, dict[str, Any]]] = {
    "light": {
        "on": {"type": "bool"},
        "brightness": {"type": "int", "min": 0, "max": 100},
        "colour_temp": {"type": "int", "min": 2200, "max": 6500},
    },
    "blind": {"position": {"type": "int", "min": 0, "max": 100}},
    "speaker": {
        "playing": {"type": "bool"},
        "volume": {"type": "int", "min": 0, "max": 100},
        "source": {"type": "enum", "values": SOURCES},
    },
    "thermostat": {
        "target_c": {"type": "number", "min": 5.0, "max": 30.0},
        "mode": {"type": "enum", "values": THERMOSTAT_MODES},
        "current_c": {"type": "readonly"},
    },
    "lock": {"locked": {"type": "bool"}},
    "sensor": {k: {"type": "readonly"} for k in ("temperature_c", "lux", "occupied", "door_open")},
}

# id, room, kind, name, controllable, stored state
FLAT: list[tuple[str, str, str, str, bool, dict[str, Any]]] = [
    ("study_lamp", "study", "light", "Study lamp", True, {"on": True, "brightness": 70, "colour_temp": 4000}),
    ("study_blind", "study", "blind", "Study blind", True, {"position": 50}),
    ("study_sensor", "study", "sensor", "Study sensor", False, {"occupied": True}),
    ("study_speaker", "study", "speaker", "Study speaker", True, {"playing": False, "volume": 20, "source": "off"}),
    ("bedroom_lamp", "bedroom", "light", "Bedroom lamp", True, {"on": False, "brightness": 40, "colour_temp": 2700}),
    ("bedroom_blind", "bedroom", "blind", "Bedroom blind", True, {"position": 50}),
    ("bedroom_sensor", "bedroom", "sensor", "Bedroom sensor", False, {"occupied": False}),
    ("living_lamp", "living_room", "light", "Living room lamp", True, {"on": False, "brightness": 60, "colour_temp": 3000}),
    ("thermostat", "living_room", "thermostat", "Thermostat", True, {"target_c": 19.5, "mode": "heat"}),
    ("living_sensor", "living_room", "sensor", "Living room sensor", False, {"occupied": False}),
    ("front_door_lock", "hall", "lock", "Front door lock", False, {"locked": True}),
    ("hall_sensor", "hall", "sensor", "Hall sensor", False, {"occupied": False, "door_open": False}),
]
ROOMS = ["study", "bedroom", "living_room", "hall"]
INITIAL_TEMPS = {"study": 18.5, "bedroom": 17.5, "living_room": 19.0, "hall": 16.5}

_DDL = """
CREATE TABLE IF NOT EXISTS home_device(
  id TEXT PRIMARY KEY, room TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL,
  controllable INTEGER NOT NULL, state TEXT NOT NULL, ord INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS home_room(name TEXT PRIMARY KEY, temp_c REAL NOT NULL);
CREATE TABLE IF NOT EXISTS home_meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS home_change(
  seq INTEGER PRIMARY KEY AUTOINCREMENT, mission_id TEXT, actor TEXT NOT NULL, device TEXT NOT NULL,
  setting TEXT NOT NULL, from_value TEXT, to_value TEXT, at TEXT NOT NULL);
"""


def outside_temp_c(at: datetime) -> float:
    """Deterministic outside temperature: coolest around 03:00, warmest around 15:00."""
    hour = at.hour + at.minute / 60
    return round(7.0 + 5.0 * math.cos((hour - 15.0) / 24.0 * 2 * math.pi), 2)


def daylight_lux(at: datetime) -> float:
    hour = at.hour + at.minute / 60
    if not 7.0 <= hour <= 19.0:
        return 0.0
    return 10000.0 * math.sin(math.pi * (hour - 7.0) / 12.0)


def time_of_day(at: datetime) -> str:
    h = at.hour
    if 6 <= h < 12:
        return "morning"
    if 12 <= h < 18:
        return "afternoon"
    if 18 <= h < 22:
        return "evening"
    return "night"


class Bad(ValueError):
    """A request the simulation refuses; carries a stable rule id and a plain reason."""

    def __init__(self, rule: str, reason: str):
        super().__init__(reason)
        self.rule, self.reason = rule, reason


def normalise(spec: dict[str, Any], value: Any) -> Any:
    """Validate and normalise ``value`` against a setting spec. Raises Bad."""
    t = spec["type"]
    if t == "bool":
        if not isinstance(value, bool):
            raise Bad("home.invalid_setting", "this setting takes true or false")
        return value
    if t == "enum":
        if not isinstance(value, str) or value not in spec["values"]:
            raise Bad("home.invalid_setting", f"this setting takes one of: {', '.join(spec['values'])}")
        return value
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise Bad("home.invalid_setting", "this setting takes a number")
    if isinstance(value, float) and not math.isfinite(value):
        raise Bad("home.invalid_setting", "this setting takes a finite number")
    if t == "int":
        if isinstance(value, float):
            if not value.is_integer():
                raise Bad("home.invalid_setting", "this setting takes a whole number")
            value = int(value)
    else:
        value = float(value)
    if not spec["min"] <= value <= spec["max"]:
        raise Bad("home.out_of_range", f"value must be between {spec['min']} and {spec['max']}")
    return value


class HomeOrgan:
    name = "home"
    title = "Home (simulated)"
    description = (
        "A small simulated flat with lamps, blinds, a speaker, a thermostat, sensors and a front-door lock. "
        "It is a stateful simulation: the state is real and inspectable, but no real devices are connected."
    )
    simulated = True

    def __init__(self, db: Database, ledger: Any, *, now: Callable[[], datetime] = utcnow,
                 tz: tzinfo | None = None) -> None:
        self._db, self._ledger, self._now, self._tz = db, ledger, now, tz
        db.script(_DDL)

    # ---- time ------------------------------------------------------------------------------------------
    def local(self, at: datetime | None = None) -> datetime:
        """The injected clock in local time (``tz`` if given, else the machine's zone)."""
        at = at or self._now()
        if self._tz is not None:
            return at.astimezone(self._tz)
        return at.astimezone() if at.tzinfo else at

    # ---- Organ protocol --------------------------------------------------------------------------------
    def capabilities(self) -> list[Any]:
        from .capabilities import build_home_capabilities
        return build_home_capabilities(self)

    def state(self) -> dict[str, Any]:
        self._advance()
        local = self.local()
        return {
            "simulated": True,
            "note": NOTE,
            "rooms": self.rooms(),
            "readings": {"outside_c": outside_temp_c(local), "time_of_day": time_of_day(local)},
            "now": self._now().isoformat(),
        }

    def owner_actions(self) -> dict[str, dict[str, Any]]:
        return {
            "set": {
                "description": "Set a setting on any simulated device, including the front-door lock. No grant limits apply.",
                "args": {
                    "type": "object",
                    "properties": {
                        "device": {"type": "string"},
                        "setting": {"type": "string"},
                        "value": {"type": ["number", "boolean", "string"]},
                    },
                    "required": ["device", "setting", "value"],
                    "additionalProperties": False,
                },
            },
            "scene": {
                "description": "Apply a preset combination of simulated device settings.",
                "args": {
                    "type": "object",
                    "properties": {"name": {"type": "string", "enum": list(SCENES)}},
                    "required": ["name"],
                    "additionalProperties": False,
                },
            },
        }

    def owner_act(self, action: str, args: dict[str, Any]) -> dict[str, Any]:
        if action == "set":
            if not isinstance(args, dict) or set(args) != {"device", "setting", "value"}:
                raise ValueError("set needs exactly: device, setting, value")
            try:
                self.apply(args["device"], args["setting"], args["value"], actor="owner", mission_id=None)
            except Bad as e:
                raise ValueError(e.reason) from None
            return self.device(args["device"]) or {}
        if action == "scene":
            name = args.get("name") if isinstance(args, dict) else None
            if name not in SCENES:
                raise ValueError(f"unknown scene: {name!r}; choose one of {', '.join(SCENES)}")
            for device, setting, value in SCENES[name]:
                self.apply(device, setting, value, actor="owner", mission_id=None)
            return self.state()
        raise ValueError(f"unknown owner action: {action!r}")

    def seed(self, *, profile: str = "researcher") -> None:
        if self._db.one("SELECT 1 FROM home_device LIMIT 1"):
            return
        with self._db.transaction():
            for i, (did, room, kind, name, ctrl, st) in enumerate(FLAT):
                self._db.execute("INSERT OR IGNORE INTO home_device VALUES (?,?,?,?,?,?,?)",
                                 (did, room, kind, name, int(ctrl), json.dumps(st), i))
            for room, t in INITIAL_TEMPS.items():
                self._db.execute("INSERT OR IGNORE INTO home_room VALUES (?,?)", (room, t))
            self._db.execute("INSERT OR IGNORE INTO home_meta VALUES ('last_update', ?)", (self._now().isoformat(),))

    # ---- reads (pure: no drift, no writes) ---------------------------------------------------------------
    def _temps(self) -> dict[str, float]:
        return {r["name"]: r["temp_c"] for r in self._db.query("SELECT name, temp_c FROM home_room")}

    def _rows(self) -> list[dict[str, Any]]:
        return [{"id": r["id"], "room": r["room"], "kind": r["kind"], "name": r["name"],
                 "controllable": bool(r["controllable"]), "stored": json.loads(r["state"])}
                for r in self._db.query("SELECT * FROM home_device ORDER BY ord")]

    def _view(self, row: dict[str, Any], rows: list[dict[str, Any]], temps: dict[str, float]) -> dict[str, Any]:
        st = dict(row["stored"])
        room, kind = row["room"], row["kind"]
        if kind == "thermostat":
            st["current_c"] = round(temps.get(room, 0.0), 1)
        elif kind == "sensor":
            st["temperature_c"] = round(temps.get(room, 0.0), 1)
            st["lux"] = self._lux(room, rows)
        return {"id": row["id"], "kind": kind, "name": row["name"], "state": st,
                "controllable_by_inhabitants": row["controllable"] and kind != "lock"}

    def _lux(self, room: str, rows: list[dict[str, Any]]) -> int:
        """Daylight x blind position (a fixed 30% for rooms with no blind) plus the lamps' brightness."""
        blind = next((r for r in rows if r["room"] == room and r["kind"] == "blind"), None)
        pos = blind["stored"]["position"] if blind else 30
        lux = daylight_lux(self.local()) * 0.05 * pos / 100
        for r in rows:
            if r["room"] == room and r["kind"] == "light" and r["stored"]["on"]:
                lux += r["stored"]["brightness"] * 2
        return int(round(lux))

    def rooms(self, room: str | None = None) -> list[dict[str, Any]]:
        self.seed()
        rows, temps = self._rows(), self._temps()
        return [{"name": name, "devices": [self._view(r, rows, temps) for r in rows if r["room"] == name]}
                for name in ROOMS if not room or name == room]

    def device(self, device_id: Any) -> dict[str, Any] | None:
        """One device as shown to callers (plus its room), or None. Pure read."""
        if not isinstance(device_id, str):
            return None
        self.seed()
        rows, temps = self._rows(), self._temps()
        row = next((r for r in rows if r["id"] == device_id), None)
        if row is None:
            return None
        return {**self._view(row, rows, temps), "room": row["room"]}

    def change_count(self, mission_id: str) -> int:
        r = self._db.one("SELECT COUNT(*) AS n FROM home_change WHERE mission_id=?", (mission_id,))
        return int(r["n"])

    # ---- writes ----------------------------------------------------------------------------------------
    def _emit(self, actor: str, change: str, detail: dict[str, Any]) -> None:
        self._ledger.append(K.WORLD_CHANGED, actor=actor,
                            data={"organ": "home", "change": change, "detail": detail, "simulated": True})

    def _advance(self) -> None:
        """Apply whole elapsed 10-minute steps of drift since the last update (lazy; deterministic)."""
        self.seed()
        last = datetime.fromisoformat(self._db.one("SELECT value FROM home_meta WHERE key='last_update'")["value"])
        now = self._now()
        steps = int((now - last) // STEP)
        if steps <= 0:
            return
        rows, temps = self._rows(), self._temps()
        thermo = next(r for r in rows if r["kind"] == "thermostat")
        heating = thermo["stored"]["mode"] == "heat"
        before = dict(temps)
        # Each 10-minute step closes DRIFT_FRACTION of the gap to the goal. The outside temperature is
        # sampled once, at the end of the elapsed window (a stated simplification).
        outside = outside_temp_c(self.local(now))
        keep = (1 - DRIFT_FRACTION) ** steps
        for room in ROOMS:
            goal = thermo["stored"]["target_c"] if (heating and room == thermo["room"]) else outside
            temps[room] = round(goal + (temps[room] - goal) * keep, 2)
        with self._db.transaction():
            for room, t in temps.items():
                self._db.execute("UPDATE home_room SET temp_c=? WHERE name=?", (t, room))
            self._db.execute("UPDATE home_meta SET value=? WHERE key='last_update'",
                             ((last + steps * STEP).isoformat(),))
        if round(before[thermo["room"]], 1) != round(temps[thermo["room"]], 1):
            self._emit("habitat", "drift", {
                "device": "thermostat", "setting": "current_c",
                "from": round(before[thermo["room"]], 1), "to": round(temps[thermo["room"]], 1),
                "rooms": {k: round(v, 1) for k, v in temps.items()},
            })

    def apply(self, device_id: str, setting: str, value: Any, *, actor: str, mission_id: str | None) -> tuple[bool, Any, Any]:
        """Validate and apply one change; returns (changed, from, to); raises Bad on invalid input.

        Permission rules (owner-only, grants, quiet hours) belong to callers; this enforces only that the
        device and setting exist, read-only settings are never written, and type/range hold."""
        self._advance()
        dev = self.device(device_id)
        if dev is None:
            raise Bad("home.unknown_device", f"there is no device called {device_id!r}")
        spec = SETTINGS[dev["kind"]].get(setting) if isinstance(setting, str) else None
        if spec is None:
            raise Bad("home.invalid_setting", f"{device_id} has no setting {setting!r}")
        if spec["type"] == "readonly":
            raise Bad("home.read_only", f"{setting} on {device_id} is a reading and cannot be set")
        new = normalise(spec, value)
        stored = next(r for r in self._rows() if r["id"] == device_id)["stored"]
        old = stored.get(setting)
        if old == new and type(old) is type(new):
            return False, old, new
        stored[setting] = new
        self._db.execute("UPDATE home_device SET state=? WHERE id=?", (json.dumps(stored), device_id))
        self._db.execute(
            "INSERT INTO home_change(mission_id, actor, device, setting, from_value, to_value, at) VALUES (?,?,?,?,?,?,?)",
            (mission_id, actor, device_id, setting, json.dumps(old), json.dumps(new), self._now().isoformat()))
        self._emit(actor, "device_set", {"device": device_id, "setting": setting, "from": old, "to": new})
        return True, old, new


SCENES: dict[str, list[tuple[str, str, Any]]] = {
    "evening": [("study_lamp", "on", True), ("study_lamp", "brightness", 70), ("study_lamp", "colour_temp", 4000),
                ("living_lamp", "on", True), ("study_blind", "position", 50), ("thermostat", "target_c", 19.5),
                ("thermostat", "mode", "heat")],
    "night": [("study_lamp", "on", False), ("living_lamp", "on", False), ("bedroom_lamp", "on", False),
              ("study_blind", "position", 0), ("bedroom_blind", "position", 0), ("study_speaker", "playing", False),
              ("study_speaker", "source", "off"), ("thermostat", "target_c", 17.0), ("front_door_lock", "locked", True)],
    "away": [("study_lamp", "on", False), ("living_lamp", "on", False), ("bedroom_lamp", "on", False),
             ("study_speaker", "playing", False), ("study_speaker", "source", "off"),
             ("study_blind", "position", 0), ("bedroom_blind", "position", 0),
             ("thermostat", "target_c", 15.0), ("front_door_lock", "locked", True)],
    "morning": [("study_blind", "position", 100), ("bedroom_blind", "position", 100),
                ("thermostat", "target_c", 20.0), ("thermostat", "mode", "heat"), ("study_lamp", "on", False)],
}


def create_home(db: Database, ledger: Any, *, now: Callable[[], datetime] = utcnow,
                tz: tzinfo | None = None) -> HomeOrgan:
    organ = HomeOrgan(db, ledger, now=now, tz=tz)
    organ.seed()
    return organ
