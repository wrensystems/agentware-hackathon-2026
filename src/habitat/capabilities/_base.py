"""Shared machinery for capabilities: argument validation, receipts and defence-in-depth checks."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from habitat.contracts import CapabilityContext, CapabilityResult, Receipt, digest, new_id, utcnow
from habitat.contracts.governance import MissionFacts

# Protected texts shorter than this are ignored by the leak check (too likely to occur by chance).
_MIN_PROTECTED_LEN = 6


class ArgError(ValueError):
    """The arguments do not match the capability's input schema."""


def validate_args(schema: dict[str, Any], args: Any) -> dict[str, Any]:
    """Validate ``args`` against the small JSON Schema subset our capabilities use."""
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
    kind = spec.get("type")
    if kind == "string":
        if not isinstance(value, str):
            raise ArgError(f"{key} must be a string")
        if len(value) < spec.get("minLength", 0):
            raise ArgError(f"{key} must not be empty")
        if "maxLength" in spec and len(value) > spec["maxLength"]:
            raise ArgError(f"{key} is too long (max {spec['maxLength']} characters)")
    elif kind == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ArgError(f"{key} must be an integer")
        if "minimum" in spec and value < spec["minimum"]:
            raise ArgError(f"{key} must be at least {spec['minimum']}")
        if "maximum" in spec and value > spec["maximum"]:
            raise ArgError(f"{key} must be at most {spec['maximum']}")
    elif kind == "array":
        if not isinstance(value, list):
            raise ArgError(f"{key} must be an array")
        if "maxItems" in spec and len(value) > spec["maxItems"]:
            raise ArgError(f"{key} has too many items (max {spec['maxItems']})")
        for i, item in enumerate(value):
            _check(f"{key}[{i}]", spec.get("items", {}), item)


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


class BaseCapability:
    """Common ``execute`` envelope: validate, run, turn expected failures into ``ok=False`` with a receipt."""

    name: str = ""
    description: str = ""
    input_schema: dict[str, Any] = {}
    effectful: bool = False

    def __init__(self, facts: MissionFacts) -> None:
        self._facts = facts

    # -- helpers ---------------------------------------------------------------------------------------
    def ok(
        self,
        ctx: CapabilityContext,
        args: Any,
        started_at: datetime,
        content: Any,
        *,
        external_ref: str | None = None,
        detail: dict[str, Any] | None = None,
        urls: list[str] | None = None,
    ) -> CapabilityResult:
        receipt = make_receipt(
            ctx, self.name, args, status="completed", started_at=started_at, result=content,
            external_ref=external_ref, detail=detail,
        )
        return CapabilityResult(ok=True, content=content, receipt=receipt, urls=urls or [])

    def fail(
        self,
        ctx: CapabilityContext,
        args: Any,
        started_at: datetime,
        error: str,
        *,
        status: str = "failed",
        detail: dict[str, Any] | None = None,
    ) -> CapabilityResult:
        receipt = make_receipt(
            ctx, self.name, args, status=status, started_at=started_at,
            detail={"error": error[:300], **(detail or {})},
        )
        return CapabilityResult(ok=False, error=error, receipt=receipt)

    def _contains_protected(self, ctx: CapabilityContext, *texts: str) -> bool:
        try:
            protected = self._facts.protected(ctx.mission.id)
        except Exception:  # noqa: BLE001 - a broken facts store must not open the gate
            return True
        for p in protected:
            if isinstance(p, str) and len(p) >= _MIN_PROTECTED_LEN and any(p in t for t in texts):
                return True
        return False

    def _authority_problem(self, ctx: CapabilityContext) -> str | None:
        """Defence in depth: the governance layer should already have checked all of this."""
        if ctx.session.mission_id != ctx.mission.id:
            return "session does not belong to this mission"
        if ctx.session.state != "active":
            return "session is not active"
        if self.name not in ctx.mission.grant.capabilities:
            return f"this mission is not granted '{self.name}'"
        return None

    # -- envelope --------------------------------------------------------------------------------------
    async def execute(self, ctx: CapabilityContext, args: dict[str, Any]) -> CapabilityResult:
        started = utcnow()
        problem = self._authority_problem(ctx)
        if problem:
            return self.fail(ctx, args, started, f"Refused: {problem}.", status="denied")
        try:
            validate_args(self.input_schema, args)
        except ArgError as e:
            return self.fail(ctx, args, started, f"Invalid arguments: {e}.")
        return await self.run(ctx, args, started)

    async def run(self, ctx: CapabilityContext, args: dict[str, Any], started: datetime) -> CapabilityResult:
        raise NotImplementedError
