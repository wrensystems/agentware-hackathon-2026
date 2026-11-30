"""Shared primitives: identifiers, time, digests and the error vocabulary every package uses."""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any


def new_id(prefix: str) -> str:
    """Opaque identifier, e.g. ``mis_3f9a1c2b7d10``. The prefix names the kind of thing."""
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def canonical_json(value: Any) -> str:
    """Stable JSON used for digests and idempotency keys."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def digest(value: Any) -> str:
    """sha256 hex digest of a str, bytes, or JSON-serialisable value."""
    if isinstance(value, bytes):
        data = value
    elif isinstance(value, str):
        data = value.encode("utf-8")
    else:
        data = canonical_json(value).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


class HabitatError(Exception):
    """Base class. ``code`` is a stable machine-readable string recorded in the ledger."""

    code = "habitat.error"


class Unauthorized(HabitatError):
    """Unknown, revoked or exited session token."""

    code = "auth.unauthorized"


class PolicyDenied(HabitatError):
    code = "policy.denied"

    def __init__(self, rule: str, reason: str):
        super().__init__(f"{rule}: {reason}")
        self.rule = rule
        self.reason = reason


class LeaseConflict(HabitatError):
    """Another live session holds the mission."""

    code = "mission.lease_conflict"


class BudgetExceeded(HabitatError):
    """A reservation would exceed a spending ceiling. ``scope`` is ``"mission"`` or ``"global"``."""

    code = "budget.exceeded"

    def __init__(self, scope: str, detail: str = ""):
        super().__init__(f"{scope} budget exceeded. {detail}".strip())
        self.scope = scope


class KillEngaged(HabitatError):
    """The kill switch is engaged; nothing may start until the owner resets it."""

    code = "kill.engaged"


class NotFound(HabitatError):
    code = "not_found"
