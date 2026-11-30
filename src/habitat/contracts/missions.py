"""Responsibilities and missions: the habitat's authoritative operational state.

A *responsibility* is standing: a kind of work the habitat is charged with (e.g. Vault Steward). A *mission*
is one unit of that work, created by deterministic habitat code in response to an event. The habitat then
*summons* an inhabitant for it. Mission state never depends on any runtime's memory or on semantic recall.

Authority is fixed at claim time: a mission's ``Grant`` comes from its responsibility definition and is
computed before the inhabitant has read anything untrusted. Nothing read later can widen it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Literal, Protocol, Sequence, runtime_checkable

from pydantic import BaseModel, Field

from .common import utcnow
from .events import Event
from .perception import Observation


class Budget(BaseModel):
    max_turns: int = 40               # model calls per session
    max_seconds: int = 600            # wall clock per session
    max_cost_usd: float = 0.75        # per mission, across all its sessions
    max_attempts: int = 3             # sessions per mission before it fails


class Grant(BaseModel):
    """Everything an inhabitant may do on a mission. Enforced in code by governance, never by prompt."""

    capabilities: list[str]                       # tool names that may be invoked at all
    vault_write_prefixes: list[str] = Field(default_factory=list)   # vault-relative directories writes are confined to
    allow_overwrite: bool = False                 # False: vault writes are create-only
    web_search: bool = False
    web_fetch: bool = False
    budget: Budget = Field(default_factory=Budget)
    # Per-capability parameters read by capability rules, e.g. {"home": {"devices": ["study_lamp"], ...}}.
    # Like everything in a grant: fixed when the mission is created, and nothing read later can change it.
    limits: dict[str, Any] = Field(default_factory=dict)


class MissionState(str, Enum):
    PENDING = "pending"        # waiting for an inhabitant
    CLAIMED = "claimed"        # leased to a live session
    REPORTED = "reported"      # inhabitant says done; awaiting independent verification
    COMPLETED = "completed"    # verified
    BLOCKED = "blocked"        # needs the owner
    FAILED = "failed"          # verification failed or attempts exhausted
    CANCELLED = "cancelled"


class Mission(BaseModel):
    id: str
    responsibility: str
    objective: str
    observation_id: str | None = None
    state: MissionState = MissionState.PENDING
    grant: Grant
    attempt: int = 0                              # number of sessions that have claimed it
    lease_session: str | None = None
    lease_expires: datetime | None = None
    dedupe_key: str | None = None
    # Why this mission exists, set by the habitat when it is created: e.g. {"thread_id": ..., "message_id": ...}
    # for a conversation turn, {"trigger": "morning", ...} for a detected or scheduled one. Habitat-written.
    context: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
    outcome: str | None = None                    # inhabitant-reported outcome: done | blocked | failed
    summary: str | None = None


class Checkpoint(BaseModel):
    """Meaningful progress, not a serialised chat. ``next_intent`` is the departing inhabitant's handover note:
    it is an *interpretation*, shown to a successor as advice, and confers no authority."""

    mission_id: str
    seq: int
    session_id: str
    done: list[str]
    next_intent: str
    ts: datetime = Field(default_factory=utcnow)


class Receipt(BaseModel):
    """Evidence of one capability invocation. Travels inside ``capability.*`` events."""

    id: str
    mission_id: str
    session_id: str
    capability: str
    idempotency_key: str                          # sha256(mission_id, capability, canonical args)
    status: Literal["completed", "failed", "cancelled", "denied", "uncertain"]
    args_digest: str
    result_digest: str | None = None
    external_ref: str | None = None               # e.g. git commit sha, fetched URL
    detail: dict[str, Any] = Field(default_factory=dict)   # small, non-sensitive facts (path, bytes, provider, status code)
    started_at: datetime = Field(default_factory=utcnow)
    finished_at: datetime | None = None


class Check(BaseModel):
    name: str
    passed: bool
    detail: str = ""


class VerificationResult(BaseModel):
    passed: bool
    checks: list[Check] = Field(default_factory=list)


@dataclass
class VerifyContext:
    """Everything a responsibility's deterministic verifier may inspect. No model calls."""

    mission: Mission
    observation: Observation | None
    events: list[Event]                           # every ledger event for this mission
    receipts: list[Receipt]                       # extracted from ``capability.*`` events
    served_memory_ids: set[str]                   # record ids that ``orient`` actually served
    fetched_urls: set[str]                        # URLs with a completed web_fetch receipt
    vault_root: Path


@dataclass(frozen=True)
class TriggerHit:
    """One reason, found by deterministic code, for work to exist."""

    dedupe_key: str                               # the same hit found twice must not create two missions
    objective: str
    context: dict[str, Any] = field(default_factory=dict)


@dataclass
class DetectContext:
    """What a responsibility's ``detect`` may look at. Read-only views; no model, no network."""

    now: datetime
    memory: Any                                   # MemoryService
    world: dict[str, dict[str, Any]]              # organ name -> its ``state()`` snapshot
    events: Callable[..., list[Event]]            # ledger.read


@dataclass(frozen=True)
class Responsibility:
    """A standing job registered with the habitat. The core knows nothing about any particular one.

    Work for a responsibility can come into existence in three deterministic ways, and a responsibility may
    use any of them:

    * a source lands in the inbox and ``accepts(observation)`` is true;
    * the owner says something and ``on_message`` is true (one mission per owner message);
    * ``detect(ctx)`` returns hits — schedules, thresholds over observations, changes in the world.

    No model decides that work exists. A model only ever does work the habitat has already created.
    """

    name: str
    description: str
    brief: str                                    # instructions served to the inhabitant by ``orient``
    grant: Grant
    accepts: Callable[[Observation], bool]        # trigger predicate, deterministic
    objective: Callable[[Observation], str]       # one-line objective for a given observation
    verify: Callable[[VerifyContext], VerificationResult]
    tags: tuple[str, ...] = field(default_factory=tuple)
    on_message: bool = False                      # answers the owner in conversation
    detect: Callable[[DetectContext], list[TriggerHit]] | None = None
    interactive: bool = False                     # the owner is waiting: run ahead of background work


@runtime_checkable
class MissionService(Protocol):
    def register(self, responsibility: Responsibility) -> None: ...

    def responsibility(self, name: str) -> Responsibility: ...

    def create(
        self,
        responsibility: str,
        *,
        observation_id: str | None = None,
        objective: str,
        dedupe_key: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> Mission:
        """Create a pending mission with the responsibility's grant. If ``dedupe_key`` matches an existing
        mission, return that mission unchanged (duplicate events must not create duplicate work)."""
        ...

    def get(self, mission_id: str) -> Mission: ...

    def list(self, *, states: Sequence[MissionState] | None = None) -> list[Mission]: ...

    def next_pending(self) -> Mission | None:
        """Oldest pending mission, or None. Also reclaims missions whose lease has expired (emits
        ``mission.released``) so a dead inhabitant cannot hold work forever."""
        ...

    def claim(self, mission_id: str, session_id: str, *, lease_seconds: int = 120) -> Mission:
        """Atomically lease a pending mission to a session. Raises ``LeaseConflict`` if it is not pending.
        Increments ``attempt``. Emits ``mission.claimed``."""
        ...

    def renew(self, mission_id: str, session_id: str, *, lease_seconds: int = 120) -> None:
        """Extend the lease; called on every authenticated inhabitant action. Raises ``LeaseConflict`` if the
        session no longer holds it."""
        ...

    def checkpoint(self, mission_id: str, session_id: str, *, done: list[str], next_intent: str) -> Checkpoint: ...

    def checkpoints(self, mission_id: str) -> list[Checkpoint]: ...

    def report(
        self, mission_id: str, session_id: str, *, outcome: Literal["done", "blocked", "failed"], summary: str
    ) -> Mission:
        """Inhabitant's claim of the result. ``done`` -> REPORTED (awaiting verification); ``blocked`` -> BLOCKED;
        ``failed`` -> released for another attempt, or FAILED when attempts are exhausted."""
        ...

    def release(self, mission_id: str, *, reason: str) -> Mission:
        """The holding session died, was killed or timed out. Back to PENDING (or FAILED if attempts are
        exhausted). Idempotent. Emits ``mission.released`` / ``mission.failed``."""
        ...

    def conclude(self, mission_id: str, result: VerificationResult, *, repairable: bool = True) -> Mission:
        """Record independent verification. Passed -> COMPLETED. Failed and ``repairable`` -> released for another
        attempt (or FAILED when attempts are exhausted). Failed and not repairable -> BLOCKED for the owner: the
        effect has landed and another attempt could not fix it. Emits ``mission.verified`` then the outcome event."""
        ...


def receipts_from_events(events: Sequence[Event]) -> list[Receipt]:
    """Receipts are carried by ``capability.completed|failed|cancelled|denied`` events under ``data['receipt']``."""
    out: list[Receipt] = []
    for e in events:
        r = e.data.get("receipt") if e.kind.startswith("capability.") else None
        if r:
            out.append(Receipt.model_validate(r))
    return out
