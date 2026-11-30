"""The life organ's read-only capabilities: ``memory_search``, ``memory_get``, ``life_timeline``.

Each carries its own pure policy rule over ``mission.grant.limits["life"]``:

- ``domains``: list of domain names. When present, every lookup is confined to those domains; a request naming
  another domain is denied with rule ``life.domain_not_granted``.
- ``include_proposed``: bool, default True. When False, a request for proposed records is denied
  (``life.proposed_not_granted``).
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from habitat.contracts.capabilities import CapabilityContext, CapabilityResult
from habitat.contracts.common import NotFound, new_id, utcnow
from habitat.contracts.governance import PolicyDecision
from habitat.contracts.memory import MemoryRecord, MemoryService
from habitat.contracts.missions import Mission, Receipt

from ._analysis import EPISTEMIC_NOTE, timeline
from ._ingest import parse_datetime

_EPOCH = datetime(1900, 1, 1, tzinfo=timezone.utc)
MAX_SEARCH = 30
MAX_DAYS = 60
_KIND_VALUES = ["observation", "self_report", "source", "interpretation", "outcome"]


def life_limits(mission: Mission) -> dict[str, Any]:
    limits = mission.grant.limits.get("life", {}) if isinstance(mission.grant.limits, dict) else {}
    return limits if isinstance(limits, dict) else {}


def granted_domains(mission: Mission) -> list[str] | None:
    d = life_limits(mission).get("domains")
    if isinstance(d, list):
        return [str(x) for x in d]
    return None


def _deny(rule: str, reason: str) -> PolicyDecision:
    return PolicyDecision(allow=False, rule=rule, reason=reason)


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def brief(r: MemoryRecord) -> dict[str, Any]:
    out = {
        "id": r.id, "kind": r.kind, "domain": r.domain,
        "occurred_at": r.occurred_at.isoformat() if r.occurred_at else None,
        "subject": r.subject, "statement": r.statement, "source": r.source,
        "confidence": r.confidence, "status": r.status,
    }
    if r.superseded_by:
        out["superseded_by"] = r.superseded_by
    return out


class _LifeCapability:
    domain = "life"
    simulated = False
    effectful = False
    name = ""
    description = ""
    input_schema: dict[str, Any] = {}

    def __init__(self, memory: MemoryService, now: Callable[[], datetime] = utcnow):
        self._memory = memory
        self._now = now

    def rule(self, mission: Mission, args: dict[str, Any]) -> PolicyDecision | None:  # pragma: no cover
        return None

    def _run(self, mission: Mission, args: dict[str, Any]) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError

    async def execute(self, ctx: CapabilityContext, args: dict[str, Any]) -> CapabilityResult:
        started = utcnow()
        denial = self.rule(ctx.mission, args)
        try:
            if denial is not None:
                raise ValueError(denial.reason)
            content = self._run(ctx.mission, args)
            ok, error, status = True, None, "completed"
        except (ValueError, NotFound) as exc:
            content, ok, error, status = None, False, str(exc), "failed"
        receipt = Receipt(
            id=new_id("rcp"), mission_id=ctx.mission.id, session_id=ctx.session.id, capability=self.name,
            idempotency_key=ctx.idempotency_key, status=status,  # type: ignore[arg-type]
            args_digest=_digest(args), result_digest=_digest(content) if content is not None else None,
            detail={"domain": "life"}, started_at=started, finished_at=utcnow(),
        )
        return CapabilityResult(ok=ok, content=content, error=error, receipt=receipt)


class MemorySearch(_LifeCapability):
    name = "memory_search"
    description = (
        "Search the owner's personal records (sleep, activity, nutrition, physiology, journal, dreams, reflections, "
        "relationships, aspirations, priorities, beliefs, ...). Returns active records, newest first; proposed "
        "interpretations only with include_proposed=true, marked status 'proposed' (hypotheses, not the owner's "
        "view); earlier views she has replaced only with include_superseded=true (marked 'superseded', with "
        "superseded_by). Retracted records are never returned. Observations are evidence; self-reports are the owner's "
        "words; interpretations are hypotheses. Refuses domains the mission was not granted."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "keywords; every word must appear"},
            "domains": {"type": "array", "items": {"type": "string"}},
            "kinds": {"type": "array", "items": {"type": "string", "enum": _KIND_VALUES}},
            "since": {"type": "string", "description": "ISO date, inclusive"},
            "until": {"type": "string", "description": "ISO date, inclusive"},
            "limit": {"type": "integer", "minimum": 1, "maximum": MAX_SEARCH},
            "include_proposed": {"type": "boolean"},
            "include_superseded": {"type": "boolean",
                                   "description": "also return earlier views the owner has since replaced"},
        },
        "additionalProperties": False,
    }

    def rule(self, mission: Mission, args: dict[str, Any]) -> PolicyDecision | None:
        granted = granted_domains(mission)
        asked = args.get("domains")
        if asked is not None and not isinstance(asked, list):
            return _deny("life.bad_args", "domains must be a list of domain names")
        if granted is not None and asked:
            outside = sorted(set(map(str, asked)) - set(granted))
            if outside:
                return _deny("life.domain_not_granted",
                             f"this mission may not read the owner's records in: {', '.join(outside)}")
        if args.get("include_proposed") and life_limits(mission).get("include_proposed") is False:
            return _deny("life.proposed_not_granted", "this mission may not read proposed interpretations")
        return None

    def _run(self, mission: Mission, args: dict[str, Any]) -> dict[str, Any]:
        granted = granted_domains(mission)
        domains = [str(d) for d in args["domains"]] if args.get("domains") else granted
        kinds = args.get("kinds") or None
        if kinds is not None and any(k not in _KIND_VALUES for k in kinds):
            raise ValueError(f"kinds must be among {', '.join(_KIND_VALUES)}")
        since = until = None
        if args.get("since"):
            since = parse_datetime(str(args["since"]))
            if since is None:
                raise ValueError("since must be an ISO date")
        if args.get("until"):
            until = parse_datetime(str(args["until"]))
            if until is None:
                raise ValueError("until must be an ISO date")
            if len(str(args["until"]).strip()) == 10:
                until = until + timedelta(days=1) - timedelta(microseconds=1)  # the whole day
        limit = args.get("limit", 10)
        limit = max(1, min(MAX_SEARCH, int(limit) if isinstance(limit, int) else 10))
        status = ["active"]
        if args.get("include_proposed"):
            status.append("proposed")
        if args.get("include_superseded"):
            status.append("superseded")
        # A time filter always applies (from the epoch by default) so results are newest first.
        records = self._memory.query(
            kinds=kinds, text=str(args.get("query") or "") or None, status=status, limit=limit,
            domains=domains, since=since if since is not None else _EPOCH, until=until,
        )
        return {"records": [brief(r) for r in records], "note": EPISTEMIC_NOTE}


class MemoryGet(_LifeCapability):
    name = "memory_get"
    description = (
        "Read one of the owner's records in full, including its evidence references and tags. Refuses records "
        "in domains the mission was not granted, and retracted records."
    )
    input_schema = {
        "type": "object",
        "properties": {"record_id": {"type": "string"}},
        "required": ["record_id"],
        "additionalProperties": False,
    }

    def rule(self, mission: Mission, args: dict[str, Any]) -> PolicyDecision | None:
        granted = granted_domains(mission)
        if granted is None:
            return None
        try:
            record = self._memory.get(str(args.get("record_id", "")))
        except NotFound:
            return None   # execute reports the miss
        if record.domain not in granted:
            return _deny("life.domain_not_granted",
                         f"this mission may not read the owner's records in: {record.domain}")
        return None

    def _run(self, mission: Mission, args: dict[str, Any]) -> dict[str, Any]:
        record = self._memory.get(str(args.get("record_id", "")))
        if record.status == "retracted":
            raise NotFound(f"unknown memory record: {record.id}")
        if record.status == "proposed" and life_limits(mission).get("include_proposed") is False:
            raise ValueError("this mission may not read proposed interpretations")
        return {"record": record.model_dump(mode="json"), "note": EPISTEMIC_NOTE}


class LifeTimeline(_LifeCapability):
    name = "life_timeline"
    description = (
        "A compact daily time series for one domain of the owner's measured life (sleep, physiology, activity, "
        "nutrition, reflection ratings) with a summary: n, mean, min, max, last-3 mean and trend. A summary of "
        "evidence computed by the habitat, not a conclusion."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "domain": {"type": "string"},
            "days": {"type": "integer", "minimum": 1, "maximum": MAX_DAYS},
            "metric": {"type": "string", "description": "e.g. sleep_hours, hrv_ms, resting_hr, steps, caffeine_mg, mood"},
        },
        "required": ["domain"],
        "additionalProperties": False,
    }

    def rule(self, mission: Mission, args: dict[str, Any]) -> PolicyDecision | None:
        granted = granted_domains(mission)
        domain = args.get("domain")
        if granted is not None and domain not in granted:
            return _deny("life.domain_not_granted", f"this mission may not read the owner's records in: {domain}")
        return None

    def _run(self, mission: Mission, args: dict[str, Any]) -> dict[str, Any]:
        domain = str(args.get("domain") or "").strip()
        if not domain:
            raise ValueError("domain is required")
        days = args.get("days", 14)
        days = max(1, min(MAX_DAYS, int(days) if isinstance(days, int) else 14))
        metric = args.get("metric")
        return timeline(self._memory, domain=domain, days=days, metric=str(metric) if metric else None,
                        today=self._now().date())


def build_life_capabilities(memory: MemoryService, now: Callable[[], datetime] = utcnow) -> list[_LifeCapability]:
    return [MemorySearch(memory, now), MemoryGet(memory, now), LifeTimeline(memory, now)]
