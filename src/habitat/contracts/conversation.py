"""Conversation: the owner and whoever is inhabiting, talking — as habitat state.

A conversation does not live inside an agent. It is a thread of messages the habitat owns. When the owner
says something, deterministic habitat code records the message and creates a mission ("respond to this");
the habitat then summons an inhabitant for that turn, exactly as it does for any other mission. The
inhabitant orients — which now includes the recent turns of this thread — acts through governed
capabilities, and answers with the ``say`` tool. Then it leaves.

Consequences worth stating plainly:

* The next turn may be answered by a *different runtime*. Nothing is lost, because nothing was kept there.
* What the owner types is the one kind of input that can *ask* for things — but it still cannot widen a
  grant. Authority comes from the responsibility's grant and from explicit approvals, not from a message.
* Text inside the conversation that came from an inhabitant is attributed to that session and runtime.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Protocol, runtime_checkable

from pydantic import BaseModel, Field

from .common import utcnow

Role = Literal["owner", "inhabitant", "habitat"]


class Thread(BaseModel):
    id: str
    title: str = ""
    kind: Literal["conversation", "notices"] = "conversation"   # "notices": things said without being asked
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class Message(BaseModel):
    id: str
    thread_id: str
    role: Role
    text: str
    mission_id: str | None = None        # the mission that produced it (inhabitant) or that it created (owner)
    session_id: str | None = None        # which inhabitant instance said it
    runtime: str | None = None           # ... and which runtime that was
    ts: datetime = Field(default_factory=utcnow)


@runtime_checkable
class ConversationStore(Protocol):
    def open_thread(self, *, title: str = "", kind: str = "conversation") -> Thread: ...

    def notices(self) -> Thread:
        """The single standing thread for things an inhabitant says on its own initiative. Created on demand."""
        ...

    def threads(self) -> list[Thread]: ...

    def thread(self, thread_id: str) -> Thread: ...

    def append(self, thread_id: str, *, role: Role, text: str, mission_id: str | None = None,
               session_id: str | None = None, runtime: str | None = None) -> Message:
        """Store a message and emit ``conversation.owner_said`` / ``conversation.inhabitant_said``."""
        ...

    def messages(self, thread_id: str, *, limit: int = 200, before: str | None = None) -> list[Message]:
        """Oldest first."""
        ...
