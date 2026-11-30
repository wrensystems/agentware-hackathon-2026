"""Shared helpers for perception tests (self-authored fixtures only)."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from habitat.contracts.perception import Observation
from habitat.perception import normalise

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)


def run(text: str | bytes, filename: str, **kw) -> Observation:
    raw = text.encode("utf-8") if isinstance(text, str) else text
    return normalise(raw, filename=filename, now=NOW, **kw)


def view_blob(obs: Observation) -> str:
    return json.dumps(obs.inhabitant_view())


def assert_nothing_leaks(obs: Observation) -> None:
    blob = view_blob(obs)
    for q in obs.quarantined:
        assert json.dumps(q.text)[1:-1] not in blob, (q.id, q.reason)
        assert q.length == len(q.text)


def reasons(obs: Observation) -> list[str]:
    return [q.reason for q in obs.quarantined]


def codes(obs: Observation) -> list[str]:
    return [d.code for d in obs.diagnostics]
