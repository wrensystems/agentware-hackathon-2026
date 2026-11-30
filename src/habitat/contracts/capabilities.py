"""Capabilities: effects the habitat performs on an inhabitant's behalf.

An inhabitant never touches the world. It *requests* a capability; the habitat decides, executes,
records a receipt and returns the result. Because the habitat executes, it can also cancel.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field

from .governance import Session
from .missions import Mission, Receipt


@dataclass(frozen=True)
class CapabilityContext:
    session: Session
    mission: Mission
    call_id: str
    idempotency_key: str              # sha256(mission_id, capability, canonical args): same request -> same key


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
    effectful: bool                   # True if it changes anything outside the habitat's own database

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

# Implemented by the surface against habitat services (state, memory, missions):
SERVICE_TOOLS = (ORIENT, SOURCE_READ, FLAG, REMEMBER, CHECKPOINT, REPORT)
# Implemented as Capability objects (they touch the vault, the web, or the owner's task list):
EFFECT_TOOLS = (VAULT_SEARCH, VAULT_READ, VAULT_WRITE_NOTE, WEB_SEARCH, WEB_FETCH, TASK_RAISE)
ALL_TOOLS = SERVICE_TOOLS + EFFECT_TOOLS
