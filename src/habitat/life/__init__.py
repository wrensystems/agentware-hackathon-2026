"""Personal understanding: the owner's life as typed, attributed, dated records (an organ).

Public factory: ``create_life(db, ledger, memory, *, now=utcnow) -> LifeOrgan`` (an ``Organ``), whose
``ingest(filename, content) -> IngestResult`` and ``signals(now) -> list[dict]`` are also public.
Capabilities (domain ``life``, read-only): ``memory_search``, ``memory_get``, ``life_timeline``.

Observations are evidence, self-reports are the owner's own words, interpretations are hypotheses. Signals are
observations about data, never diagnoses. The seeded person (Odile Pemberthy) is fictional; her data are
synthetic and say so.
"""
from __future__ import annotations

from ._analysis import EPISTEMIC_NOTE, compute_signals, timeline
from ._capabilities import LifeTimeline, MemoryGet, MemorySearch
from ._ingest import IngestResult, parse_file
from ._organ import LifeOrgan, create_life

__all__ = [
    "EPISTEMIC_NOTE", "IngestResult", "LifeOrgan", "LifeTimeline", "MemoryGet", "MemorySearch",
    "compute_signals", "create_life", "parse_file", "timeline",
]
