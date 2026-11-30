"""Organs: the parts of the owner's world the habitat can perceive and affect.

The Frankenstein principle: the habitat does not need to invent every organ. An organ is a package that
attaches one territory of the owner's world — a calendar, a task list, a home, a body of personal records —
by supplying four things, and nothing else is needed to make it part of the habitat:

1. **State** the habitat owns or mirrors, inspectable at any time (``state()``).
2. **Capabilities** an inhabitant may request, each carrying its own policy ``rule`` (pure, model-free).
   Attaching an organ never edits the kernel, the surface or the policy engine.
3. **Owner actions**: what the human can do to that state directly, outside any inhabitant.
4. An honest label: ``simulated`` is True when the state is a stateful simulation rather than a real
   integration. Simulated organs have real, inspectable state that changes when an inhabitant acts; they
   are never presented as hardware or external services.

Every change an organ makes to its state is emitted as a ``world.changed`` event with who caused it, so the
ledger remains the one record of what happened.
"""
from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from .capabilities import Capability


@runtime_checkable
class Organ(Protocol):
    name: str                # short key: "calendar", "tasks", "home", "life"
    title: str               # for the interface: "Calendar"
    description: str         # one or two sentences: what territory this is and what is real about it
    simulated: bool          # True: a labelled stateful simulation, not a real device or external service

    def capabilities(self) -> list[Capability]:
        """The tools this organ adds to the habitat. Each has ``domain == self.name``."""
        ...

    def state(self) -> dict[str, Any]:
        """A JSON-serialisable snapshot for the interface and for trigger detection. Cheap; called often."""
        ...

    def owner_actions(self) -> dict[str, dict[str, Any]]:
        """Actions the owner can take directly: ``{action_name: {"description": ..., "args": JSON Schema}}``."""
        ...

    def owner_act(self, action: str, args: dict[str, Any]) -> dict[str, Any]:
        """Perform an owner action (actor ``owner``). Raises ``ValueError`` for bad input. Returns the new state
        of whatever changed. Emits ``world.changed``."""
        ...

    def seed(self, *, profile: str = "researcher") -> None:
        """Fill with clearly synthetic sample state for the named fictional owner. Idempotent."""
        ...
