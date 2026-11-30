"""The ``relate`` capability: an inhabitant proposes an attributed, evidence-linked connection between records."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from habitat.contracts.capabilities import CapabilityContext, CapabilityResult
from habitat.contracts.common import new_id, utcnow
from habitat.contracts.governance import PolicyDecision
from habitat.contracts.missions import Mission, Receipt

from ._model import (MAX_INHABITANT_CONFIDENCE, MAX_PER_MISSION, MAX_RECORDS, MAX_TEXT, MIN_RECORDS, RELATIONS,
                     RelationshipStore, shape_error)

NOTE = ("Stored as a proposed interpretation: a hypothesis with its evidence, attributed to you. It is not part of "
        "the owner's context unless they accept it. Nothing here establishes causation.")


def _granted_domains(mission: Mission) -> list[str] | None:
    limits = mission.grant.limits if isinstance(mission.grant.limits, dict) else {}
    life = limits.get("life", {})
    domains = life.get("domains") if isinstance(life, dict) else None
    return [str(d) for d in domains] if isinstance(domains, list) else None


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode("utf-8")).hexdigest()


class Relate:
    name = "relate"
    domain = "life"
    simulated = False
    effectful = False          # writes only a proposed memory record, never the owner's world
    description = (
        "Propose a connection between 2-8 of the owner's records (ids from memory_search / memory_get). Give the "
        "relation (co_occurs, precedes, echoes, contrasts, revises, supports, may_explain), the connection in one or "
        "two sentences, why it may matter to this person, and your confidence (0-1; values above 0.9 are lowered to "
        "0.9). Stored as a proposed interpretation the owner may accept or reject. It is a hypothesis: only "
        "may_explain suggests a direction, and no relation may assert a cause. Refuses unknown or retracted records, "
        f"records outside the mission's granted domains, and more than {MAX_PER_MISSION} calls per mission."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "records": {"type": "array", "items": {"type": "string"}, "minItems": MIN_RECORDS,
                        "maxItems": MAX_RECORDS},
            "relation": {"type": "string", "enum": list(RELATIONS)},
            "statement": {"type": "string", "maxLength": MAX_TEXT,
                          "description": "the connection, one or two sentences, phrased as a possibility"},
            "significance": {"type": "string", "maxLength": MAX_TEXT,
                             "description": "why it may matter to this person"},
            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        },
        "required": ["records", "relation", "statement", "significance", "confidence"],
        "additionalProperties": False,
    }

    def __init__(self, store: RelationshipStore):
        self._store = store

    def rule(self, mission: Mission, args: dict[str, Any]) -> PolicyDecision | None:
        reason = shape_error(args)
        if reason is not None:
            return PolicyDecision(allow=False, rule="insight.bad_args", reason=reason)
        return None

    def _run(self, ctx: CapabilityContext, args: dict[str, Any]) -> dict[str, Any]:
        reason = shape_error(args)
        if reason is not None:
            raise ValueError(reason)
        existing = self._store.by_key(ctx.idempotency_key)
        if existing is not None:
            return {"record_id": existing, "status": "proposed", "note": NOTE, "repeated": True}
        if self._store.count_for_mission(ctx.mission.id) >= MAX_PER_MISSION:
            raise ValueError(f"this mission has already proposed {MAX_PER_MISSION} relationships")
        ids = list(dict.fromkeys(str(r).strip() for r in args["records"]))
        evidence = self._store.resolve(ids, _granted_domains(ctx.mission))
        confidence = float(args["confidence"])
        clamped = confidence > MAX_INHABITANT_CONFIDENCE
        if clamped:
            confidence = MAX_INHABITANT_CONFIDENCE
        record = self._store.store(
            evidence=evidence, relation=str(args["relation"]), statement=str(args["statement"]),
            significance=str(args.get("significance") or ""), source=f"inhabitant:{ctx.session.id}",
            status="proposed", confidence=confidence, mission_id=ctx.mission.id,
            idempotency_key=ctx.idempotency_key,
        )
        out: dict[str, Any] = {"record_id": record.id, "status": record.status, "domain": record.domain,
                               "confidence": confidence, "note": NOTE}
        if clamped:
            out["confidence_note"] = (f"confidence lowered to {MAX_INHABITANT_CONFIDENCE}: an inhabitant's "
                                      "hypothesis is never recorded as near-certain")
        return out

    async def execute(self, ctx: CapabilityContext, args: dict[str, Any]) -> CapabilityResult:
        started = utcnow()
        try:
            content: Any = self._run(ctx, args)
            ok, error, status = True, None, "completed"
        except ValueError as exc:
            content, ok, error, status = None, False, str(exc), "failed"
        receipt = Receipt(
            id=new_id("rcp"), mission_id=ctx.mission.id, session_id=ctx.session.id, capability=self.name,
            idempotency_key=ctx.idempotency_key, status=status,  # type: ignore[arg-type]
            args_digest=_digest(args), result_digest=_digest(content) if content is not None else None,
            detail={"domain": "life", "record_id": content["record_id"]} if content else {"domain": "life"},
            started_at=started, finished_at=utcnow(),
        )
        return CapabilityResult(ok=ok, content=content, error=error, receipt=receipt)
