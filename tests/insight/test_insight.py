from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from starlette.applications import Starlette

from habitat.contracts import Capability, Grant, MemoryRecord, Mission
from habitat.contracts.capabilities import CapabilityContext
from habitat.contracts.governance import Session
from habitat.insight import attach, build_graph, create_routes
from habitat.ledger import open_ledger
from habitat.memory import create_memory
from habitat.store import Database

NOW = datetime(2026, 11, 29, 8, 0, tzinfo=timezone.utc)


class Hab:
    def __init__(self):
        self.db = Database()
        self.ledger = open_ledger(self.db)
        self.memory = create_memory(self.db, self.ledger, now=lambda: NOW)
        self.capabilities: dict = {}

    def register_capability(self, cap):
        self.capabilities[cap.name] = cap


@pytest.fixture
def hab():
    h = Hab()
    attach(h)
    for rid, domain in [("a", "sleep"), ("b", "journal"), ("c", "journal"), ("d", "work")]:
        add(h, rid, domain)
    return h


def add(h, rid, domain, kind="observation", status="active", evidence=(), tags=(), source="owner"):
    h.memory.add(MemoryRecord(id=rid, kind=kind, domain=domain, subject=f"{domain}:{rid}", statement=f"s {rid}",
                              source=source, status=status, evidence_refs=list(evidence), tags=list(tags),
                              occurred_at=NOW - timedelta(days=1)))


def mission(mid="mis_1", limits=None):
    return Mission(id=mid, responsibility="reflection", objective="o",
                   grant=Grant(capabilities=["relate"], limits=limits or {}))


_n = [0]


def ctx(m):
    _n[0] += 1
    return CapabilityContext(session=Session(id="ses_1", mission_id=m.id, runtime="scripted", model="none"),
                             mission=m, call_id=f"call_{_n[0]}", idempotency_key=f"k{_n[0]}")


def args(**over):
    base = {"records": ["b", "c"], "relation": "echoes", "statement": "Both entries return to the same lake.",
            "significance": "The lake may be a recurring anchor for her.", "confidence": 0.6}
    base.update(over)
    return base


def test_capability_shape(hab):
    cap = hab.capabilities["relate"]
    assert isinstance(cap, Capability)
    assert cap.name == "relate" and cap.domain == "life" and cap.effectful is False
    assert cap.input_schema["additionalProperties"] is False and callable(cap.rule)


@pytest.mark.parametrize("bad", [
    {"records": ["b"]}, {"records": ["a", "b", "c", "d", "e", "f", "g", "h", "i"]}, {"records": "b,c"},
    {"relation": "causes"}, {"statement": "x" * 401}, {"significance": "y" * 401}, {"statement": ""},
    {"confidence": 1.5}, {"confidence": "high"}, {"confidence": True},
    {"statement": "Poor sleep causes the bad journal days."},
])
def test_rule_refuses_bad_shapes(hab, bad):
    d = hab.capabilities["relate"].rule(mission(), args(**bad))
    assert d is not None and not d.allow and d.rule == "insight.bad_args"


def test_rule_allows_good_shape_and_hedged_may_explain(hab):
    rule = hab.capabilities["relate"].rule
    assert rule(mission(), args()) is None
    assert rule(mission(), args(relation="may_explain",
                                statement="Short sleep may lead to the flat journal days.")) is None


async def test_proposed_attributed_record(hab):
    cap = hab.capabilities["relate"]
    res = await cap.execute(ctx(mission()), args(confidence=0.99))
    assert res.ok and res.receipt.status == "completed" and res.receipt.capability == "relate"
    assert res.content["confidence"] == 0.9 and "confidence_note" in res.content
    rec = hab.memory.get(res.content["record_id"])
    assert rec.kind == "interpretation" and rec.status == "proposed" and rec.source == "inhabitant:ses_1"
    assert rec.evidence_refs == ["b", "c"] and rec.domain == "journal" and rec.confidence == 0.9
    assert "relationship" in rec.tags and "relation:echoes" in rec.tags and rec.occurred_at == rec.created_at
    kinds = [e.kind for e in hab.ledger.read()]
    assert "memory.added" in kinds


async def test_mixed_domains_fall_back_to_reflection(hab):
    res = await hab.capabilities["relate"].execute(ctx(mission()), args(records=["a", "b"]))
    assert hab.memory.get(res.content["record_id"]).domain == "reflection"


async def test_domain_limit_refuses_not_drops(hab):
    m = mission(limits={"life": {"domains": ["journal"]}})
    cap = hab.capabilities["relate"]
    res = await cap.execute(ctx(m), args(records=["a", "b"]))
    assert not res.ok and "sleep" in res.error and res.receipt.status == "failed"
    assert (await cap.execute(ctx(m), args())).ok


async def test_unknown_and_retracted_records_refused(hab):
    add(hab, "r", "journal", status="retracted")
    cap = hab.capabilities["relate"]
    assert not (await cap.execute(ctx(mission()), args(records=["b", "zzz"]))).ok
    assert not (await cap.execute(ctx(mission()), args(records=["b", "r"]))).ok


async def test_three_per_mission(hab):
    cap = hab.capabilities["relate"]
    m = mission()
    for _ in range(3):
        assert (await cap.execute(ctx(m), args())).ok
    res = await cap.execute(ctx(m), args())
    assert not res.ok and "3" in res.error
    assert (await cap.execute(ctx(mission("mis_2")), args())).ok


async def test_same_idempotency_key_does_not_duplicate(hab):
    cap = hab.capabilities["relate"]
    c = ctx(mission())
    first = await cap.execute(c, args())
    again = await cap.execute(c, args())
    assert again.content["record_id"] == first.content["record_id"]


async def test_graph_shape_focus_dangling_and_retracted(hab):
    cap = hab.capabilities["relate"]
    r1 = (await cap.execute(ctx(mission()), args())).content["record_id"]
    r2 = (await cap.execute(ctx(mission()), args(records=["a", "d"], relation="co_occurs",
                                                    statement="Late work nights co-occur with short sleep."))
          ).content["record_id"]
    # a seeded interpretation with one stored and one dangling reference
    add(hab, "seed", "reflection", kind="interpretation", evidence=["a", "gone"], source="inhabitant:seed")
    add(hab, "orphan", "reflection", kind="interpretation", evidence=["gone"])     # no stored evidence
    add(hab, "dead", "reflection", kind="interpretation", status="retracted", evidence=["a", "b"])

    g = build_graph(hab._insight_store)
    rel = {r["id"]: r for r in g["relationships"]}
    assert set(rel) == {r1, r2, "seed"}
    assert rel[r1]["relation"] == "echoes" and rel[r1]["significance"].startswith("The lake")
    assert rel[r1]["status"] == "proposed" and rel[r1]["evidence"] == ["b", "c"]
    assert rel["seed"]["relation"] == "interprets" and rel["seed"]["evidence"] == ["a"]
    assert g["diagnostics"] == [{"relationship": "seed", "dangling_evidence": 1}]
    types = {n["id"]: n["type"] for n in g["nodes"]}
    assert types[r1] == "relationship" and types["a"] == "record" and "gone" not in types
    assert {"from": r1, "to": "b", "role": "evidence"}.items() <= next(
        e for e in g["edges"] if e["from"] == r1 and e["to"] == "b").items()

    focused = build_graph(hab._insight_store, focus="d")
    assert [r["id"] for r in focused["relationships"]] == [r2]
    only_active = build_graph(hab._insight_store, status=["active"])
    assert {r["id"] for r in only_active["relationships"]} == {"seed"}
    assert len(build_graph(hab._insight_store, limit=1)["relationships"]) == 1


async def _call(app, method, path, body=None):
    raw = json.dumps(body).encode("utf-8") if body is not None else b""
    path_part, _, query = path.partition("?")
    scope = {"type": "http", "method": method, "path": path_part, "raw_path": path_part.encode(),
             "query_string": query.encode(), "headers": [(b"content-type", b"application/json")],
             "http_version": "1.1", "scheme": "http", "server": ("t", 80), "client": ("t", 1), "root_path": ""}
    sent = False
    out: dict = {"body": b""}

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": raw, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(msg):
        if msg["type"] == "http.response.start":
            out["status"] = msg["status"]
        elif msg["type"] == "http.response.body":
            out["body"] += msg.get("body", b"")

    await app(scope, receive, send)
    return out["status"], json.loads(out["body"] or b"null")


async def test_owner_post_and_graph_route(hab):
    app = Starlette(routes=create_routes(hab))
    status, body = await _call(app, "POST", "/api/relationships",
                               {"relation": "supports", "statement": "The swim log supports her note.",
                                "evidence": ["b", "d"], "significance": "mine"})
    assert status == 201 and body["source"] == "owner" and body["status"] == "active"
    rec = hab.memory.get(body["id"])
    assert rec.kind == "interpretation" and rec.source == "owner" and rec.status == "active"
    status, _ = await _call(app, "POST", "/api/relationships",
                            {"relation": "supports", "statement": "x", "evidence": ["nope"]})
    assert status == 400
    status, _ = await _call(app, "POST", "/api/relationships", {"relation": "bogus", "statement": "x",
                                                                "evidence": ["b"]})
    assert status == 400
    status, g = await _call(app, "GET", "/api/graph?status=active&focus=d&limit=10")
    assert status == 200 and [r["id"] for r in g["relationships"]] == [body["id"]]
    hab.memory.revise(body["id"], status="retracted")
    status, g = await _call(app, "GET", "/api/graph")
    assert g["relationships"] == []
