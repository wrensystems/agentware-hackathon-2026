"""The relationship graph served to the owner: records and the attributed interpretations that link them."""
from __future__ import annotations

from typing import Any

from habitat.contracts.common import NotFound
from habitat.contracts.memory import MemoryRecord

from ._model import DEFAULT_RELATION, RelationshipStore

STATUSES = ("active", "proposed", "superseded")
MAX_LIMIT = 1000


def _iso(dt: Any) -> str | None:
    return dt.isoformat() if dt is not None else None


def _node(r: MemoryRecord, type_: str) -> dict[str, Any]:
    return {"id": r.id, "type": type_, "kind": r.kind, "domain": r.domain, "subject": r.subject,
            "statement": r.statement, "occurred_at": _iso(r.occurred_at), "status": r.status, "source": r.source,
            "confidence": r.confidence}


def _relation(store: RelationshipStore, r: MemoryRecord) -> tuple[str, str]:
    meta = store.meta(r.id)
    if meta:
        return meta["relation"], meta["significance"]
    for tag in r.tags:
        if tag.startswith("relation:"):
            return tag.split(":", 1)[1], ""
    return DEFAULT_RELATION, ""


def build_graph(store: RelationshipStore, *, status: list[str] | None = None, focus: str | None = None,
                limit: int = 200) -> dict[str, Any]:
    wanted = [s for s in (status or ["active", "proposed"]) if s in STATUSES]   # retracted never shown
    limit = max(1, min(MAX_LIMIT, limit))
    candidates = store.memory.query(kinds=["interpretation"], status=wanted, limit=100_000)  # type: ignore[arg-type]
    candidates = [c for c in candidates if c.evidence_refs]
    candidates.sort(key=lambda r: (r.created_at, r.id), reverse=True)

    cache: dict[str, MemoryRecord | None] = {}

    def lookup(rid: str) -> MemoryRecord | None:
        if rid not in cache:
            try:
                rec = store.memory.get(rid)
                cache[rid] = rec if rec.status != "retracted" else None
            except NotFound:
                cache[rid] = None
        return cache[rid]

    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    relationships: list[dict[str, Any]] = []
    diagnostics: list[dict[str, Any]] = []
    for rel in candidates:
        if len(relationships) >= limit:
            break
        resolved = [rid for rid in dict.fromkeys(rel.evidence_refs) if lookup(rid) is not None]
        dangling = [rid for rid in rel.evidence_refs if rid not in resolved]
        if not resolved:
            continue                     # an interpretation with no stored evidence is not a relationship
        if focus and focus != rel.id and focus not in resolved:
            continue
        if dangling:
            diagnostics.append({"relationship": rel.id, "dangling_evidence": len(dangling)})
        relation, significance = _relation(store, rel)
        relationships.append({
            "id": rel.id, "relation": relation, "statement": rel.statement, "significance": significance,
            "status": rel.status, "source": rel.source, "confidence": rel.confidence, "evidence": resolved,
            "created_at": _iso(rel.created_at),
        })
        nodes[rel.id] = _node(rel, "relationship")
        for rid in resolved:
            if rid not in nodes:
                nodes[rid] = _node(lookup(rid), "record")  # type: ignore[arg-type]
            edges.append({"id": f"{rel.id}->{rid}", "from": rel.id, "to": rid, "role": "evidence"})
    # A relationship may itself be evidence for another; it stays typed as a relationship node.
    for rel in relationships:
        nodes[rel["id"]]["type"] = "relationship"
    return {"nodes": list(nodes.values()), "edges": edges, "relationships": relationships,
            "diagnostics": diagnostics}
