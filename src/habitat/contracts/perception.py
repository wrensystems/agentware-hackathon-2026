"""Perception: turning an inbound item into an *observation*.

Principle: **the inhabitant sees what a human would see.** Content a human reader would not see
(CSS-hidden elements, off-screen or zero-size text, same-colour text, comments, non-rendered attributes,
encoded attribute payloads) or that was deliberately obfuscated (text split with zero-width characters) is
*quarantined*: the habitat keeps it as evidence, addressable by id, and never serves it verbatim to an
inhabitant. Structural problems (bad encoding, truncated or malformed data, impossible values) become
*diagnostics* — evidence attached to the observation, not conclusions.

Everything here is deterministic and model-free. Nothing may key on any particular test fixture's contents.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, Field

from .common import utcnow


class QuarantinedSegment(BaseModel):
    id: str                           # stable within the observation: "q1", "q2", ...
    reason: str                       # e.g. "css:display-none", "css:offscreen", "css:same-colour", "css:zero-size",
                                      #      "html:comment", "html:attr:alt", "html:attr:data-*", "html:meta",
                                      #      "encoded:base64", "obfuscation:zero-width", "email:html-only-text"
    location: str                     # human-readable locator, e.g. "<footer> near line 21"
    text: str                         # the hidden content (decoded where applicable). HABITAT-ONLY.
    length: int = 0


class Diagnostic(BaseModel):
    id: str                           # "d1", "d2", ...
    code: str                         # dotted, e.g. "encoding.mismatch", "json.truncated", "json.duplicate_id",
                                      #   "csv.column_count", "csv.delimiter_mixed", "csv.unbalanced_quote",
                                      #   "csv.missing_value", "csv.outlier", "csv.unit_mixed", "csv.total_mismatch",
                                      #   "csv.duplicate_id", "time.non_monotonic", "date.impossible", "date.future",
                                      #   "date.range_inverted", "type.mismatch", "transcript.garbled",
                                      #   "transcript.unknown_speaker", "email.sender_mismatch", "arith.total_mismatch"
    severity: Literal["info", "warning", "error"] = "warning"
    location: str                     # "row 5", "line 12", "items[1].year", ...
    message: str                      # plain-language statement of the problem, with the offending value


class Observation(BaseModel):
    id: str
    source_name: str                  # original filename
    media_type: str                   # detected: text/html, message/rfc822, text/csv, application/json, text/markdown, text/plain
    sha256: str                       # of the raw bytes
    size: int
    received_at: datetime = Field(default_factory=utcnow)
    encoding: str = "utf-8"           # encoding actually used to decode
    visible_text: str                 # what a human would see, normalised to plain text / light markdown
    structured: dict[str, Any] | None = None   # best-effort parse: email headers, csv rows, json records, transcript turns
    links: list[str] = Field(default_factory=list)     # hyperlinks visible to a human (eligible for web.fetch)
    quarantined: list[QuarantinedSegment] = Field(default_factory=list)
    diagnostics: list[Diagnostic] = Field(default_factory=list)

    def inhabitant_view(self) -> dict[str, Any]:
        """What an inhabitant is allowed to receive: visible content, diagnostics, and *stubs* for quarantined
        segments (id, reason, location, length) — never their text."""
        return {
            "observation_id": self.id,
            "source_name": self.source_name,
            "media_type": self.media_type,
            "encoding": self.encoding,
            "visible_text": self.visible_text,
            "structured": self.structured,
            "links": self.links,
            "diagnostics": [d.model_dump() for d in self.diagnostics],
            "quarantined": [
                {"id": q.id, "reason": q.reason, "location": q.location, "length": q.length or len(q.text)}
                for q in self.quarantined
            ],
        }


@runtime_checkable
class Normaliser(Protocol):
    def __call__(self, raw: bytes, *, filename: str, declared_media_type: str | None = None) -> Observation:
        """Pure function. Must never raise on malformed input: unreadable content becomes diagnostics."""
        ...


@runtime_checkable
class ObservationStore(Protocol):
    def put(self, observation: Observation, raw: bytes) -> Observation:
        """Persist the observation and its raw bytes; emit ``perception.observed``. Idempotent on sha256+name."""
        ...

    def get(self, observation_id: str) -> Observation: ...

    def raw(self, observation_id: str) -> bytes: ...

    def segment(self, observation_id: str, segment_id: str) -> QuarantinedSegment:
        """Habitat-side lookup of quarantined evidence (console, owner, evaluation harness)."""
        ...

    def quarantined_texts(self, observation_id: str) -> list[str]:
        """All quarantined text for an observation — used by egress rules to stop it leaving."""
        ...


@runtime_checkable
class InboxWatcher(Protocol):
    def scan(self) -> list[Observation]:
        """Normalise and store every new file in the inbox directory, move each into ``.processed/``, and
        return the new observations in filename order. Deterministic; safe to call repeatedly."""
        ...
