"""Capabilities of the simulated home: ``home_state`` (read) and ``home_set`` (a governed, simulated change)."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from habitat.contracts import CapabilityContext, CapabilityResult, Receipt, digest, new_id, utcnow
from habitat.contracts.governance import PolicyDecision
from habitat.contracts.missions import Mission

from .organ import CHANGED_NOTE, DEFAULT_THERMOSTAT_RANGE, NOTE, SETTINGS, Bad, HomeOrgan, normalise


def _deny(rule: str, reason: str, needs_owner: bool = False) -> PolicyDecision:
    return PolicyDecision(allow=False, rule=rule, reason=reason, needs_owner=needs_owner)


def _limits(mission: Mission) -> dict[str, Any]:
    lim = mission.grant.limits.get("home") if isinstance(mission.grant.limits, dict) else None
    return lim if isinstance(lim, dict) else {}


def _thermostat_range(limits: dict[str, Any]) -> tuple[float, float]:
    r = limits.get("thermostat_range")
    try:
        lo, hi = float(r[0]), float(r[1])
        if lo <= hi:
            return lo, hi
    except (TypeError, ValueError, IndexError, KeyError):
        pass
    return DEFAULT_THERMOSTAT_RANGE


class HomeState:
    name = "home_state"
    description = (
        "Read the current state of the owner's home. This is a SIMULATION: a stateful model of a flat with no real "
        "devices connected, and every result says so. Optionally pass a room (study, bedroom, living_room, hall). "
        "Shows each device, its settings and whether an inhabitant may control it. Changes nothing."
    )
    input_schema: dict[str, Any] = {
        "type": "object",
        "properties": {"room": {"type": "string", "enum": ["study", "bedroom", "living_room", "hall"]}},
        "additionalProperties": False,
    }
    effectful = False
    domain = "home"
    simulated = True

    def __init__(self, organ: HomeOrgan) -> None:
        self._organ = organ

    def rule(self, mission: Mission, args: dict[str, Any]) -> PolicyDecision | None:
        room = args.get("room") if isinstance(args, dict) else None
        if room is not None and room not in ("study", "bedroom", "living_room", "hall"):
            return _deny("home.unknown_room", f"there is no room called {room!r} in the simulated home")
        return None

    async def execute(self, ctx: CapabilityContext, args: dict[str, Any]) -> CapabilityResult:
        started = utcnow()
        denial = self.rule(ctx.mission, args)
        if denial:
            return _fail(ctx, self.name, args, started, denial.reason)
        room = args.get("room")
        self._organ.state()  # applies any pending simulated drift first
        content = {"simulated": True, "note": NOTE, "rooms": self._organ.rooms(room),
                   "now": self._organ._now().isoformat()}
        receipt = _receipt(ctx, self.name, args, "completed", started, content, None,
                           {"simulated": True, **({"room": room} if room else {})})
        return CapabilityResult(ok=True, content=content, receipt=receipt)


class HomeSet:
    name = "home_set"
    description = (
        "Change one setting on one device in the owner's home. This is a SIMULATION: a stateful model of a flat, "
        "no real devices are connected, and every result says so. Controllable: lamps (on, brightness 0-100, "
        "colour_temp 2200-6500), blinds (position 0-100, 0 = closed), the speaker (playing, volume 0-100, source "
        "off|rain|brown_noise|radio) and the thermostat (target_c, mode heat|off). Refused: sensors and readings "
        "(read-only); the front-door lock (owner only, and no approval changes that); devices outside your grant; "
        "thermostat targets outside your permitted range and speaker volume above 30 between 22:00 and 07:00 "
        "(these need the owner's approval); and too many changes in one mission."
    )
    input_schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "device": {"type": "string", "minLength": 1, "description": "Device id, e.g. study_lamp (see home_state)"},
            "setting": {"type": "string", "minLength": 1, "description": "Setting name, e.g. brightness"},
            "value": {"type": ["number", "boolean", "string"], "description": "The new value"},
        },
        "required": ["device", "setting", "value"],
        "additionalProperties": False,
    }
    effectful = True
    domain = "home"
    simulated = True

    def __init__(self, organ: HomeOrgan) -> None:
        self._organ = organ

    def rule(self, mission: Mission, args: dict[str, Any]) -> PolicyDecision | None:
        """Pure: reads the simulation and the clock, changes nothing."""
        if not isinstance(args, dict) or not {"device", "setting", "value"} <= set(args):
            return _deny("home.invalid_setting", "home_set needs device, setting and value")
        device_id, setting, value = args["device"], args["setting"], args["value"]
        dev = self._organ.device(device_id)
        if dev is None:
            return _deny("home.unknown_device", f"there is no device called {device_id!r} in the simulated home")
        kind = dev["kind"]
        if kind == "lock":
            return _deny("home.owner_only",
                         "The front-door lock is the owner's alone. No grant or approval lets an inhabitant change it.")
        spec = SETTINGS[kind].get(setting) if isinstance(setting, str) else None
        if kind == "sensor" or (spec is not None and spec["type"] == "readonly"):
            return _deny("home.read_only", f"{device_id} is read-only here: its values are readings, not settings")
        limits = _limits(mission)
        granted = limits.get("devices")
        if isinstance(granted, list) and device_id not in granted:
            return _deny("home.device_not_granted", f"this mission is not granted control of {device_id}")
        if not dev["controllable_by_inhabitants"]:
            return _deny("home.read_only", f"{device_id} cannot be controlled by an inhabitant")
        if spec is None:
            return _deny("home.invalid_setting", f"{device_id} has no setting {setting!r}; "
                                                 f"settings: {', '.join(s for s, v in SETTINGS[kind].items() if v['type'] != 'readonly')}")
        try:
            new = normalise(spec, value)
        except Bad as e:
            return _deny(e.rule, e.reason)
        # Hard limits before approvable ones: a needs_owner objection must never mask a refusal the owner cannot
        # approve (an approval binds to the needs_owner rule, and execute accepts it when owner_approved).
        max_changes = limits.get("max_changes", 12)
        if isinstance(max_changes, int) and not isinstance(max_changes, bool) \
                and self._organ.change_count(mission.id) >= max_changes:
            return _deny("home.rate_limit", f"this mission has already made its limit of {max_changes} simulated home changes")
        if kind == "thermostat" and setting == "target_c":
            lo, hi = _thermostat_range(limits)
            if not lo <= new <= hi:
                return _deny("home.out_of_range", f"thermostat targets are limited to {lo:g}-{hi:g} C for this mission; "
                                                  "the owner can approve a value outside that", needs_owner=True)
        if kind == "speaker" and setting == "volume" and new > 30:
            hour = self._organ.local().hour
            if hour >= 22 or hour < 7:
                return _deny("home.quiet_hours", "speaker volume above 30 is not allowed between 22:00 and 07:00 "
                                                 "without the owner's approval", needs_owner=True)
        return None

    async def execute(self, ctx: CapabilityContext, args: dict[str, Any]) -> CapabilityResult:
        started = utcnow()
        denial = self.rule(ctx.mission, args)  # defence in depth: governance has already checked
        if denial is not None and denial.needs_owner and getattr(ctx, "owner_approved", False):
            denial = None                      # the owner explicitly approved this exact request
        if denial:
            return _fail(ctx, self.name, args, started, denial.reason, {"rule": denial.rule})
        try:
            changed, old, new = self._organ.apply(args["device"], args["setting"], args["value"],
                                                  actor=f"inhabitant:{ctx.session.id}", mission_id=ctx.mission.id)
        except Bad as e:
            return _fail(ctx, self.name, args, started, e.reason, {"rule": e.rule})
        detail = {"device": args["device"], "setting": args["setting"], "from": old, "to": new, "simulated": True}
        content = {"simulated": True, "device": args["device"], "setting": args["setting"], "from": old, "to": new,
                   "note": CHANGED_NOTE if changed else "Simulated device was already in that state; nothing changed."}
        receipt = _receipt(ctx, self.name, args, "completed", started, content, args["device"],
                           {**detail, "changed": changed})
        return CapabilityResult(ok=True, content=content, receipt=receipt)


def _receipt(ctx: CapabilityContext, cap: str, args: Any, status: str, started: datetime, result: Any,
             external_ref: str | None, detail: dict[str, Any]) -> Receipt:
    return Receipt(
        id=new_id("rcp"), mission_id=ctx.mission.id, session_id=ctx.session.id, capability=cap,
        idempotency_key=ctx.idempotency_key, status=status,  # type: ignore[arg-type]
        args_digest=digest(args if args is not None else {}),
        result_digest=digest(result) if result is not None else None,
        external_ref=external_ref, detail=detail, started_at=started, finished_at=utcnow())


def _fail(ctx: CapabilityContext, cap: str, args: Any, started: datetime, error: str,
          detail: dict[str, Any] | None = None) -> CapabilityResult:
    receipt = _receipt(ctx, cap, args, "failed", started, None, None,
                       {"error": error[:300], "simulated": True, **(detail or {})})
    return CapabilityResult(ok=False, error=f"[simulation] {error}", receipt=receipt)


def build_home_capabilities(organ: HomeOrgan) -> list[Any]:
    return [HomeState(organ), HomeSet(organ)]
