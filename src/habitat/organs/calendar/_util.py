"""Small helpers for this organ: argument validation, receipts and events. Kept local so the organ imports
only ``habitat.contracts`` and ``habitat.store``."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from habitat.contracts import CapabilityContext, PolicyDecision, Receipt, digest, new_id, utcnow


class ArgError(ValueError):
    """The arguments do not match the schema."""


_TYPES = {
    "string": str,
    "integer": int,
    "boolean": bool,
    "null": type(None),
}


def validate(schema: dict[str, Any], args: Any) -> dict[str, Any]:
    """Validate ``args`` against the small JSON Schema subset this organ uses. Raises ``ArgError``."""
    if not isinstance(args, dict):
        raise ArgError("arguments must be a JSON object")
    props: dict[str, Any] = schema.get("properties", {})
    extra = sorted(set(args) - set(props))
    if extra:
        raise ArgError(f"unexpected argument(s): {', '.join(extra)}")
    for req in schema.get("required", []):
        if req not in args:
            raise ArgError(f"missing required argument: {req}")
    for key, value in args.items():
        _check(key, props[key], value)
    return args


def _check(key: str, spec: dict[str, Any], value: Any) -> None:
    kinds = spec.get("type")
    kinds = [kinds] if isinstance(kinds, str) else list(kinds or [])
    if kinds:
        ok = False
        for k in kinds:
            t = _TYPES[k]
            if k == "integer" and isinstance(value, bool):
                continue
            if isinstance(value, t):
                ok = True
                break
        if not ok:
            raise ArgError(f"{key} must be of type {' or '.join(kinds)}")
    if "enum" in spec and value not in spec["enum"]:
        raise ArgError(f"{key} must be one of: {', '.join(str(v) for v in spec['enum'])}")
    if isinstance(value, str):
        if len(value.strip()) < spec.get("minLength", 0):
            raise ArgError(f"{key} must not be empty")
        if "maxLength" in spec and len(value) > spec["maxLength"]:
            raise ArgError(f"{key} is too long (max {spec['maxLength']} characters)")
    if isinstance(value, int) and not isinstance(value, bool):
        if "minimum" in spec and value < spec["minimum"]:
            raise ArgError(f"{key} must be at least {spec['minimum']}")
        if "maximum" in spec and value > spec["maximum"]:
            raise ArgError(f"{key} must be at most {spec['maximum']}")


def deny(rule: str, reason: str, *, needs_owner: bool = False) -> PolicyDecision:
    return PolicyDecision(allow=False, rule=rule, reason=reason, needs_owner=needs_owner)


def make_receipt(
    ctx: CapabilityContext,
    capability: str,
    args: Any,
    *,
    status: str,
    started_at: datetime,
    result: Any = None,
    external_ref: str | None = None,
    detail: dict[str, Any] | None = None,
) -> Receipt:
    return Receipt(
        id=new_id("rcp"),
        mission_id=ctx.mission.id,
        session_id=ctx.session.id,
        capability=capability,
        idempotency_key=ctx.idempotency_key,
        status=status,  # type: ignore[arg-type]
        args_digest=digest(args if args is not None else {}),
        result_digest=digest(result) if result is not None else None,
        external_ref=external_ref,
        detail=detail or {},
        started_at=started_at,
        finished_at=utcnow(),
    )


def enforce_in_execute(ctx: CapabilityContext, decision: PolicyDecision | None) -> PolicyDecision | None:
    """Defence in depth: which rule denials ``execute`` itself refuses.

    Denials the owner cannot approve are always refused. A denial marked ``needs_owner`` can be lifted by an
    owner approval, which only the policy layer knows about; the current ``CapabilityContext`` does not carry
    it. If a future context exposes ``approved`` we enforce those too; until then we rely on policy for them.
    """
    if decision is None or decision.allow:
        return None
    if not decision.needs_owner:
        return decision
    approved = getattr(ctx, "approved", None)
    if approved is False:
        return decision
    return None
