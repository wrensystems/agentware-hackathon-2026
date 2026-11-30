"""Insight: the cognitive relationship model.

A *relationship* is an interpretation record (``kind="interpretation"``) whose ``evidence_refs`` name other stored
records. It is an attributed hypothesis: it says who proposed the connection (an inhabitant's session, or the
owner), which records it rests on, how confident the proposer was, and why it may matter. It is not a fact.

- An inhabitant proposes one with the ``relate`` capability. It is stored ``status="proposed"`` and is not part
  of the owner's context until the owner accepts it (``/api/memory/{id}/accept``); they may reject or later
  retract it, and history is kept.
- The owner may record a connection of their own (``POST /api/relationships``); it is active at once.
- ``GET /api/graph`` serves records and relationships as nodes with evidence edges. Interpretations seeded with
  a profile appear too, with relation ``interprets``.

Nothing here infers causation. The habitat does not compute relationships; it stores what someone proposed,
refuses statements that assert a cause, caps an inhabitant's confidence below certainty, and keeps every
connection traceable to its evidence.
"""
from __future__ import annotations

from typing import Any

from habitat.contracts.events import K

from ._graph import build_graph
from ._model import RELATIONS, RelationshipStore, shape_error
from ._relate import Relate

__all__ = ["attach", "create_routes", "build_graph", "Relate", "RelationshipStore", "RELATIONS"]

_ATTR = "_insight_store"


def _store(habitat: Any) -> RelationshipStore:
    store = getattr(habitat, _ATTR, None)
    if store is None:
        store = RelationshipStore(habitat.db, habitat.memory)
        setattr(habitat, _ATTR, store)
    return store


def attach(habitat: Any) -> None:
    habitat.register_capability(Relate(_store(habitat)))


def create_routes(habitat: Any) -> list[Any]:
    from starlette.requests import Request
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    store = _store(habitat)

    async def graph(request: Request) -> JSONResponse:
        q = request.query_params
        status = [s.strip() for s in (q.get("status") or "active,proposed").split(",") if s.strip()]
        try:
            limit = int(q.get("limit") or 200)
        except ValueError:
            return JSONResponse({"error": "limit must be an integer"}, status_code=400)
        focus = (q.get("focus") or "").strip() or None
        return JSONResponse(build_graph(store, status=status, focus=focus, limit=limit))

    async def relationships(request: Request) -> JSONResponse:
        try:
            body = await request.json()
        except Exception:
            body = None
        if not isinstance(body, dict):
            return JSONResponse({"error": "a JSON object is required"}, status_code=400)
        reason = shape_error(body, owner=True)
        if reason is not None:
            return JSONResponse({"error": reason}, status_code=400)
        ids = list(dict.fromkeys(str(r).strip() for r in body["evidence"]))
        try:
            evidence = store.resolve(ids)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        record = store.store(evidence=evidence, relation=str(body["relation"]), statement=str(body["statement"]),
                             significance=str(body.get("significance") or ""), source="owner", status="active",
                             confidence=None)
        habitat.ledger.append(K.NOTE, actor="owner", data={
            "message": f"owner recorded a relationship ({body['relation']}) between {len(ids)} records",
            "record_id": record.id})
        view = next((r for r in build_graph(store, focus=record.id, status=["active"])["relationships"]
                     if r["id"] == record.id), {"id": record.id})
        return JSONResponse(view, status_code=201)

    return [Route("/api/graph", graph, methods=["GET"]),
            Route("/api/relationships", relationships, methods=["POST"])]
