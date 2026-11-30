"""Memory and epistemology: typed, attributed records about the owner and their world.

The ``kind`` of a record says what sort of knowledge it is. These are never merged:

- ``observation``     something a sensor or source showed (evidence)
- ``self_report``     something the owner said about themselves (preference, goal, belief, open question)
- ``source``          a claim retrieved from an external source (attributed, not endorsed)
- ``interpretation``  a hypothesis someone formed (an inhabitant's proposals land here, ``status="proposed"``)
- ``outcome``         a verified result of an action (linked to a receipt)

Knowledge is not authority: no record, whatever it says, changes what an inhabitant may do.
This is cognitive state — revisable, uncertain. It is deliberately separate from mission state.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Protocol, Sequence, runtime_checkable

from pydantic import BaseModel, Field

from .common import utcnow
from .missions import Mission
from .perception import Observation

RecordKind = Literal["observation", "self_report", "source", "interpretation", "outcome"]
RecordStatus = Literal["active", "proposed", "superseded", "retracted"]


class MemoryRecord(BaseModel):
    id: str
    kind: RecordKind
    # Which territory of the owner's life this is about. Open vocabulary; the life organ seeds:
    # "sleep", "activity", "nutrition", "physiology", "journal", "dream", "reflection", "relationship",
    # "aspiration", "priority", "belief", "preference", "history", "work", "conversation", "general".
    domain: str = "general"
    occurred_at: datetime | None = None   # when the thing happened (a night's sleep, a journal entry's date)
    subject: str                      # short topic key, e.g. "belief:small-sample-results", "interest:retrieval"
    statement: str                    # the content, one or two sentences
    source: str                       # provenance: "owner", "inhabitant:<session>", "mission:<id>", a URL, a file name
    evidence_refs: list[str] = Field(default_factory=list)   # observation ids, receipt ids, quarantine ids, URLs
    confidence: float | None = None   # 0..1 where meaningful; None for self-reports
    status: RecordStatus = "active"
    tags: list[str] = Field(default_factory=list)
    valid_from: datetime = Field(default_factory=utcnow)
    valid_to: datetime | None = None
    superseded_by: str | None = None
    created_at: datetime = Field(default_factory=utcnow)


@runtime_checkable
class MemoryService(Protocol):
    def add(self, record: MemoryRecord) -> MemoryRecord: ...

    def get(self, record_id: str) -> MemoryRecord: ...

    def query(
        self,
        *,
        kinds: Sequence[RecordKind] | None = None,
        subject_prefix: str | None = None,
        text: str | None = None,
        status: Sequence[RecordStatus] = ("active",),
        limit: int = 50,
        domains: Sequence[str] | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[MemoryRecord]:
        """Deterministic lookup. ``text`` is a keyword match over subject, statement and tags. ``since`` /
        ``until`` filter on ``occurred_at`` (falling back to ``valid_from``). Newest first when a time
        filter or a domain filter is given, otherwise as before."""
        ...

    def orientation(
        self, mission: Mission, observation: Observation | None, *, session_id: str, limit: int = 12
    ) -> list[MemoryRecord]:
        """The owner context most relevant to this mission, ranked deterministically (keyword overlap with the
        objective and the observation's visible text; self-reports and active records first). Emits
        ``memory.served`` with exactly the record ids returned — the verifier relies on that event."""
        ...

    def propose(
        self,
        *,
        mission_id: str,
        session_id: str,
        subject: str,
        statement: str,
        evidence_refs: list[str],
        confidence: float | None = None,
    ) -> MemoryRecord:
        """An inhabitant's proposed interpretation. Stored as ``kind="interpretation"``, ``status="proposed"``,
        ``source="inhabitant:<session>"``. Emits ``memory.proposed``. It is never active until the owner accepts."""
        ...

    def revise(self, record_id: str, *, status: RecordStatus, superseded_by: str | None = None) -> MemoryRecord:
        """Owner-side correction. History is preserved: records are superseded or retracted, not deleted."""
        ...
