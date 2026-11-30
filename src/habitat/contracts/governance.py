"""Governance: who may act, what they may do, and how everything is stopped.

Three separations hold throughout: knowledge is not authority; registration is not authorization;
discovering a capability is not permission to invoke it. All enforcement is code, outside any model prompt.
"""
from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any, Awaitable, Callable, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, Field

from .common import utcnow
from .missions import Mission


class Session(BaseModel):
    """One inhabitant instance: a concrete running process with its own short-lived authority."""

    id: str
    mission_id: str
    runtime: str                      # e.g. "openai-agents", "reference", "scripted"
    model: str                        # model id the session may request through the gateway
    state: Literal["active", "revoked", "exited"] = "active"
    attested_tools: list[str] | None = None
    started_at: datetime = Field(default_factory=utcnow)
    ended_at: datetime | None = None
    end_reason: str | None = None


@runtime_checkable
class SessionRegistry(Protocol):
    def issue(self, *, mission_id: str, runtime: str, model: str) -> tuple[Session, str]:
        """Create a session and return it with its bearer token. Only a hash of the token is stored.
        Raises ``KillEngaged`` while the kill switch is engaged. Emits ``session.issued``."""
        ...

    def authenticate(self, token: str) -> Session:
        """Resolve a bearer token to an *active* session. Raises ``Unauthorized`` for unknown, revoked or
        exited sessions. Constant-time comparison."""
        ...

    def attest(self, session_id: str, tool_names: list[str], *, permitted: list[str]) -> None:
        """Record the tool list the runtime actually exposes to its model. If it contains anything outside
        ``permitted`` the session is revoked, ``session.rejected`` is emitted and ``PolicyDenied`` is raised."""
        ...

    def revoke(self, session_id: str, *, reason: str) -> None: ...

    def revoke_all(self, *, reason: str) -> list[str]:
        """Revoke every active session; return their ids."""
        ...

    def mark_exited(self, session_id: str, *, exit_code: int | None) -> None: ...

    def get(self, session_id: str) -> Session: ...

    def active(self) -> list[Session]: ...


class PolicyDecision(BaseModel):
    allow: bool
    rule: str                         # stable rule id, e.g. "grant.capability", "vault.create_only", "egress.url_provenance"
    reason: str                       # plain-language, safe to show the inhabitant and the owner
    needs_owner: bool = False         # denied now, but the owner could approve it (surfaced as a task)


@runtime_checkable
class MissionFacts(Protocol):
    """What a mission has legitimately encountered. Egress rules are provenance checks against these facts."""

    def add_urls(self, mission_id: str, urls: list[str], *, origin: str) -> None:
        """Record URLs that arrived from a trusted channel: ``origin`` is ``"observation"`` (visible links in
        the source), ``"search"`` (a search result) or ``"page"`` (a link on a fetched page)."""
        ...

    def knows_url(self, mission_id: str, url: str) -> bool:
        """True only for an exact (normalised) URL previously added. Model-composed URLs never match."""
        ...

    def add_protected(self, mission_id: str, texts: list[str], *, origin: str) -> None:
        """Record text that must not leave the habitat (quarantined segments, credential-shaped strings found
        in the source)."""
        ...

    def protected(self, mission_id: str) -> list[str]: ...

    def note_source(self, mission_id: str, text: str) -> None:
        """Record the source's visible text so that identifier-like tokens copied verbatim from it (reference
        and booking codes, account and order numbers) can be kept out of *web egress*. They may still be written
        into the owner's own notes; they are simply not sent to third-party search."""
        ...

    def identifiers(self, mission_id: str) -> list[str]: ...


@runtime_checkable
class Policy(Protocol):
    def decide(
        self, *, session: Session, mission: Mission, capability: str, args: dict[str, Any]
    ) -> PolicyDecision:
        """Pure decision, no side effects, no model. Must be total: any exception is a denial."""
        ...

    def register(self, capability: str, rule: Any = None) -> None:
        """Make a capability beyond the original twelve known to policy, with its own rule (``RuleFn``) or
        none. An unregistered name is always denied. The common checks apply to every capability."""
        ...


class CallRecord(BaseModel):
    call_id: str
    session_id: str | None
    mission_id: str | None
    kind: Literal["capability", "inference"]
    name: str                         # capability name or model id
    phase: Literal["queued", "in_flight", "completed", "cancelled", "failed"] = "queued"
    started_at: datetime = Field(default_factory=utcnow)


@runtime_checkable
class CallRegistry(Protocol):
    """Every call the habitat is holding on an inhabitant's behalf. This is why the kill switch can cancel
    pending calls regardless of runtime: the habitat, not the agent, is the one waiting on them."""

    async def run(self, record: CallRecord, work: Callable[[], Awaitable[Any]]) -> Any:
        """Execute ``work`` as a tracked, cancellable task. Raises ``asyncio.CancelledError`` to the caller if
        cancelled. Raises ``KillEngaged`` without starting if the kill switch is engaged."""
        ...

    def in_flight(self) -> list[CallRecord]: ...

    async def cancel_all(self, *, session_id: str | None = None) -> list[CallRecord]:
        """Cancel tracked calls (all, or one session's) and wait for them to unwind. Returns what was cancelled."""
        ...


class KillReport(BaseModel):
    reason: str
    triggered_at: datetime = Field(default_factory=utcnow)
    sessions_revoked: list[str] = Field(default_factory=list)
    calls_cancelled: list[CallRecord] = Field(default_factory=list)
    processes_terminated: list[int] = Field(default_factory=list)
    missions_released: list[str] = Field(default_factory=list)
    duration_ms: int = 0


@runtime_checkable
class KillSwitch(Protocol):
    """One action stops everything. Order matters: (1) engage, so nothing new starts; (2) revoke every
    session, so both channels refuse; (3) cancel in-flight calls; (4) terminate inhabitant processes;
    (5) release missions; (6) record. It does not undo effects that already landed."""

    def engaged(self) -> bool: ...

    async def trigger(self, *, reason: str, actor: str = "owner") -> KillReport: ...

    def reset(self, *, actor: str = "owner") -> None: ...

    def on_terminate(self, hook: Callable[[], Awaitable[list[int]]]) -> None:
        """Register the supervisor's process-termination hook (returns the pids it killed)."""
        ...
