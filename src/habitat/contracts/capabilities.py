"""Capabilities: effects the habitat performs on an inhabitant's behalf.

An inhabitant never touches the world. It *requests* a capability; the habitat decides, executes,
records a receipt and returns the result. Because the habitat executes, it can also cancel.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Protocol, runtime_checkable

from pydantic import BaseModel, Field

from .governance import PolicyDecision, Session
from .missions import Mission, Receipt

# A capability's own policy rule: pure, model-free, no side effects. Return None to allow, or a denying
# PolicyDecision (set ``needs_owner=True`` when the owner could approve this exact request).
# It runs after the common checks (kill switch, session, lease, grant, protected content in every string
# argument), so a rule only has to express what is specific to its capability.
RuleFn = Callable[[Mission, dict[str, Any]], "PolicyDecision | None"]


@dataclass(frozen=True)
class CapabilityContext:
    session: Session
    mission: Mission
    call_id: str
    idempotency_key: str              # sha256(mission_id, capability, canonical args): same request -> same key
    # True only when the habitat is carrying out a request the owner explicitly approved. A capability's own
    # defence-in-depth check must then accept what its rule would refuse *with needs_owner* (and nothing else).
    owner_approved: bool = False


class CapabilityResult(BaseModel):
    ok: bool
    content: Any = None               # JSON-serialisable; shown to the inhabitant
    error: str | None = None          # plain-language; shown to the inhabitant when ok is False
    receipt: Receipt | None = None
    urls: list[str] = Field(default_factory=list)   # URLs this result legitimately introduces (search hits, page links)


@runtime_checkable
class Capability(Protocol):
    name: str                         # [a-z_]+ ; this is the MCP tool name
    description: str                  # for the model: what it does, when to use it, what it will refuse
    input_schema: dict[str, Any]      # JSON Schema (object, additionalProperties false)
    effectful: bool                   # True if it changes the owner's world (vault, calendar, home, ...)
    # Optional attributes (read with getattr; older capabilities omit them):
    #   domain: str      which organ it belongs to ("vault", "web", "calendar", "home", "life", ...). Default "core".
    #   simulated: bool  True when it acts on a labelled simulation rather than a real system. Default False.
    #   rule: RuleFn     the capability's own policy rule. Default: none beyond the common checks.

    async def execute(self, ctx: CapabilityContext, args: dict[str, Any]) -> CapabilityResult:
        """Perform the effect. Must be cancellation-safe: on ``asyncio.CancelledError`` clean up and re-raise.
        Must be idempotent on ``ctx.idempotency_key`` where the target allows it, and must reconcile against
        the target before repeating an effect whose earlier outcome is uncertain. Expected failures return
        ``ok=False`` with a receipt; they do not raise."""
        ...


# Tool names. The MCP surface exposes exactly these; a mission's Grant selects among them.
ORIENT = "orient"
SOURCE_READ = "source_read"
VAULT_SEARCH = "vault_search"
VAULT_READ = "vault_read"
VAULT_WRITE_NOTE = "vault_write_note"
WEB_SEARCH = "web_search"
WEB_FETCH = "web_fetch"
TASK_RAISE = "task_raise"
FLAG = "flag"
REMEMBER = "remember"
CHECKPOINT = "checkpoint"
REPORT = "report"

SAY = "say"                           # speak to the owner (a conversation reply, or an unprompted notice)
CONVERSATION_HISTORY = "conversation_history"

# The original twelve. The tool surface is no longer fixed: organs register more capabilities at start-up,
# and each inhabitant is shown exactly the tools its mission's grant names. These constants remain because
# the kernel implements the service tools itself and the first responsibility (Vault Steward) is granted
# exactly these.
SERVICE_TOOLS = (ORIENT, SOURCE_READ, FLAG, REMEMBER, CHECKPOINT, REPORT)
EFFECT_TOOLS = (VAULT_SEARCH, VAULT_READ, VAULT_WRITE_NOTE, WEB_SEARCH, WEB_FETCH, TASK_RAISE)
ALL_TOOLS = SERVICE_TOOLS + EFFECT_TOOLS
# Service tools every responsibility may be granted, including the conversational ones.
KERNEL_TOOLS = SERVICE_TOOLS + (SAY, CONVERSATION_HISTORY)
