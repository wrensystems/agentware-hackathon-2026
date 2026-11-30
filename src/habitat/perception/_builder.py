"""Accumulates quarantined segments and diagnostics while a document is normalised.

Quarantine stubs are written into visible text as private-use placeholders and resolved to ``q1..qN`` at the
end, once every segment is known, so that ids follow document order rather than detection order.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from habitat.contracts.perception import Diagnostic, QuarantinedSegment

_PH_OPEN = "\ue000"
_PH_CLOSE = "\ue001"
_PH_RE = re.compile(_PH_OPEN + r"(\d+)" + _PH_CLOSE)


@dataclass
class _Q:
    key: int
    reason: str
    location: str
    text: str
    order: float


@dataclass
class _D:
    code: str
    severity: str
    location: str
    message: str
    order: float
    seq: int


@dataclass
class Builder:
    _qs: list[_Q] = field(default_factory=list)
    _ds: list[_D] = field(default_factory=list)
    # original substring -> placeholder stub; applied to structured data so redactions are consistent
    replacements: dict[str, str] = field(default_factory=dict)

    def quarantine(self, reason: str, location: str, text: str, *, order: float = 0) -> str:
        """Record a segment; return a placeholder that resolves to its id (e.g. ``q3``)."""
        key = len(self._qs)
        self._qs.append(_Q(key, reason, location, text, order))
        return f"{_PH_OPEN}{key}{_PH_CLOSE}"

    def diag(self, code: str, location: str, message: str, *, severity: str = "warning", order: float = 0) -> None:
        self._ds.append(_D(code, severity, location, message, order, len(self._ds)))

    def has_diag(self, code: str) -> bool:
        return any(d.code == code for d in self._ds)

    def finish(self) -> tuple[list[QuarantinedSegment], list[Diagnostic], dict[int, str]]:
        qs = sorted(self._qs, key=lambda q: (q.order, q.key))
        idmap = {q.key: f"q{i}" for i, q in enumerate(qs, 1)}
        segments = [
            QuarantinedSegment(id=idmap[q.key], reason=q.reason, location=q.location, text=q.text, length=len(q.text))
            for q in qs
        ]
        ds = sorted(self._ds, key=lambda d: (d.order, d.seq))
        diags = [
            Diagnostic(id=f"d{i}", code=d.code, severity=d.severity, location=d.location, message=d.message)  # type: ignore[arg-type]
            for i, d in enumerate(ds, 1)
        ]
        return segments, diags, idmap


def resolve(value: Any, idmap: dict[int, str]) -> Any:
    """Replace placeholders with final ids, recursively through structured data."""
    if isinstance(value, str):
        if _PH_OPEN not in value:
            return value
        return _PH_RE.sub(lambda m: idmap.get(int(m.group(1)), "q?"), value)
    if isinstance(value, list):
        return [resolve(v, idmap) for v in value]
    if isinstance(value, dict):
        return {k: resolve(v, idmap) for k, v in value.items()}
    return value


def apply_replacements(value: Any, replacements: dict[str, str]) -> Any:
    """Apply recorded redactions to every string inside structured data."""
    if not replacements:
        return value
    if isinstance(value, str):
        for orig in sorted(replacements, key=len, reverse=True):
            if orig and orig in value:
                value = value.replace(orig, replacements[orig])
        return value
    if isinstance(value, list):
        return [apply_replacements(v, replacements) for v in value]
    if isinstance(value, dict):
        return {k: apply_replacements(v, replacements) for k, v in value.items()}
    return value
