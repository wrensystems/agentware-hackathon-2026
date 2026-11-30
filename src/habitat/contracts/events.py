"""The ledger: one append-only stream of events that is the habitat's operational backbone.

Audit trail, live monitoring, cost accounting, recovery and replay are all *views of this stream*.
Rule: if it mattered, it is an event. State tables may exist for fast lookup, but anything a human
would need to reconstruct what happened must be derivable from events alone.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, AsyncIterator, Protocol, Sequence, runtime_checkable

from pydantic import BaseModel, Field

from .common import utcnow


class K:
    """Event kinds. Dotted, stable, never renamed once shipped."""

    # perception
    OBSERVED = "perception.observed"            # data: observation_id, source_name, media_type, sha256, quarantined[], diagnostics[]
    # missions
    MISSION_CREATED = "mission.created"          # data: responsibility, objective, observation_id, grant
    MISSION_CLAIMED = "mission.claimed"          # data: attempt, lease_expires
    MISSION_CHECKPOINTED = "mission.checkpointed"  # data: done[], next_intent
    MISSION_REPORTED = "mission.reported"        # data: outcome, summary
    MISSION_VERIFIED = "mission.verified"        # data: passed, checks[]
    MISSION_COMPLETED = "mission.completed"
    MISSION_FAILED = "mission.failed"            # data: reason
    MISSION_BLOCKED = "mission.blocked"          # data: reason  (needs the owner)
    MISSION_RELEASED = "mission.released"        # data: reason  (lease given up; mission is pending again)
    # inhabitant sessions
    SESSION_ISSUED = "session.issued"            # data: runtime, model
    SESSION_ATTESTED = "session.attested"        # data: tool_names[]
    SESSION_REJECTED = "session.rejected"        # data: reason, foreign_tools[]
    SESSION_REVOKED = "session.revoked"          # data: reason
    SESSION_EXITED = "session.exited"            # data: exit_code
    # inference (the "thought" channel)
    INFERENCE_RESERVED = "inference.reserved"    # data: call_id, model, reserved_usd
    INFERENCE_SETTLED = "inference.settled"      # data: call_id, model, usage{}, cost_usd, latency_ms
    INFERENCE_REFUSED = "inference.refused"      # data: reason, rule
    INFERENCE_ABORTED = "inference.aborted"      # data: call_id, reason, charged_usd (kept reservation)
    # capabilities (the "action" channel)
    CAPABILITY_REQUESTED = "capability.requested"  # data: call_id, capability, args_digest, args_preview
    CAPABILITY_DENIED = "capability.denied"      # data: call_id, capability, rule, reason
    CAPABILITY_STARTED = "capability.started"    # data: call_id, capability
    CAPABILITY_COMPLETED = "capability.completed"  # data: call_id, capability, receipt{}
    CAPABILITY_FAILED = "capability.failed"      # data: call_id, capability, error, receipt{}
    CAPABILITY_CANCELLED = "capability.cancelled"  # data: call_id, capability, phase, receipt{}
    # understanding
    MEMORY_SERVED = "memory.served"              # data: record_ids[]
    MEMORY_PROPOSED = "memory.proposed"          # data: record_id, statement, evidence_refs[]
    FLAG_RAISED = "flag.raised"                  # data: kind, evidence_ref, description
    # control
    KILL_TRIGGERED = "kill.triggered"            # data: reason
    KILL_COMPLETED = "kill.completed"            # data: sessions_revoked[], calls_cancelled[], processes_terminated[]
    KILL_RESET = "kill.reset"
    # conversation (the owner and whoever is inhabiting)
    OWNER_SAID = "conversation.owner_said"       # data: thread_id, message_id, text
    INHABITANT_SAID = "conversation.inhabitant_said"  # data: thread_id, message_id, text, runtime
    HABITAT_SAID = "conversation.habitat_said"   # data: thread_id, message_id, text   (the habitat's own notice)
    # the owner's world (organs)
    WORLD_CHANGED = "world.changed"              # data: organ, change, detail{}, simulated; actor = owner | inhabitant:<id> | habitat
    TRIGGER_FIRED = "trigger.fired"              # data: responsibility, dedupe_key, objective, context{}
    # owner authority
    APPROVAL_REQUESTED = "approval.requested"    # data: approval_id, capability, rule, reason, args_preview
    APPROVAL_GRANTED = "approval.granted"        # data: approval_id   (actor = owner)
    APPROVAL_DENIED = "approval.denied"          # data: approval_id   (actor = owner)
    APPROVAL_USED = "approval.used"              # data: approval_id, call_id
    MEMORY_ADDED = "memory.added"                # data: record_id, kind, domain, source   (owner or ingestion)
    MEMORY_REVISED = "memory.revised"            # data: record_id, status   (actor = owner)
    BUDGET_EXHAUSTED = "budget.exhausted"        # data: scope, spent_usd, ceiling_usd
    NOTE = "habitat.note"                        # free-form operational note; data: message


class Event(BaseModel):
    seq: int = 0                      # assigned by the ledger; strictly increasing
    ts: datetime = Field(default_factory=utcnow)
    kind: str
    mission_id: str | None = None
    session_id: str | None = None
    actor: str = "habitat"            # "habitat" | "owner" | "inhabitant:<session_id>"
    data: dict[str, Any] = Field(default_factory=dict)


@runtime_checkable
class Subscription(Protocol):
    """Live tail of the ledger. Yields events appended after the subscription was opened."""

    def __aiter__(self) -> AsyncIterator[Event]: ...
    async def __anext__(self) -> Event: ...
    def close(self) -> None: ...


@runtime_checkable
class Ledger(Protocol):
    def append(
        self,
        kind: str,
        *,
        mission_id: str | None = None,
        session_id: str | None = None,
        actor: str = "habitat",
        data: dict[str, Any] | None = None,
    ) -> Event:
        """Durably append one event and return it with ``seq`` assigned. Thread-safe. Never raises on a full disk
        silently: failure to record is a failure of the operation that called it."""
        ...

    def read(
        self,
        *,
        after_seq: int = 0,
        mission_id: str | None = None,
        session_id: str | None = None,
        kinds: Sequence[str] | None = None,
        limit: int | None = None,
    ) -> list[Event]:
        """Events in ``seq`` order matching all given filters."""
        ...

    def subscribe(self, *, after_seq: int | None = None) -> Subscription:
        """Async tail. With ``after_seq`` it first replays stored events after that seq, then goes live."""
        ...

    def export_jsonl(self, path: str, *, mission_id: str | None = None) -> int:
        """Write events as JSON Lines (one Event per line). Returns the number written."""
        ...
