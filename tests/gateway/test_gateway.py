"""Inference gateway: policing, budgets, settlement, cancellation. Offline: upstream is a MockTransport."""
from __future__ import annotations

import asyncio
import json
import threading
from pathlib import Path
from typing import Any

import httpx2
import pytest
from starlette.applications import Starlette

from habitat.config import Settings
from habitat.contracts import (
    Budget,
    BudgetExceeded,
    Event,
    Grant,
    K,
    KillEngaged,
    Mission,
    MissionState,
    ModelPrice,
    PolicyDenied,
    Session,
    Unauthorized,
    Usage,
)
from habitat.gateway import StaticPriceTable, create_gateway_routes, create_spend_ledger, default_prices

# Built at runtime so the secret guard never sees a key-shaped literal.
REAL_KEY = "sk" + "-" + "habitattest" + "Q" * 24
TOKEN = "session-token-1"
MODEL = "gpt-6.2-sol"


# -- fakes -------------------------------------------------------------------------------------------------
class FakeLedger:
    def __init__(self) -> None:
        self.events: list[Event] = []
        self._lock = threading.Lock()

    def append(self, kind, *, mission_id=None, session_id=None, actor="habitat", data=None):
        with self._lock:
            e = Event(seq=len(self.events) + 1, kind=kind, mission_id=mission_id, session_id=session_id,
                      actor=actor, data=data or {})
            self.events.append(e)
            return e

    def read(self, *, after_seq=0, mission_id=None, session_id=None, kinds=None, limit=None):
        return [e for e in self.events if (session_id is None or e.session_id == session_id)
                and (kinds is None or e.kind in kinds)]

    def kinds(self) -> list[str]:
        return [e.kind for e in self.events]

    def of(self, kind: str) -> list[Event]:
        return [e for e in self.events if e.kind == kind]


class FakeSessions:
    def __init__(self, model: str = MODEL) -> None:
        self.session = Session(id="ses_1", mission_id="mis_1", runtime="test", model=model)
        self.revoked = False

    def authenticate(self, token: str) -> Session:
        if token != TOKEN or self.revoked:
            raise Unauthorized("no")
        return self.session

    def attest(self, session_id: str, tool_names: list[str], *, permitted: list[str]) -> None:
        self.attested = list(tool_names)
        foreign = [n for n in tool_names if n not in permitted]
        if foreign:
            self.revoked = True
            raise PolicyDenied("session.attestation", f"foreign tools: {foreign}")


class FakeMissions:
    def __init__(self, budget: Budget) -> None:
        self.mission = Mission(id="mis_1", responsibility="r", objective="o",
                               grant=Grant(capabilities=["orient", "report", "vault_read", "ok", "a"], budget=budget),
                               state=MissionState.CLAIMED, lease_session="ses_1")
        self.renewed = 0

    def get(self, mission_id: str) -> Mission:
        return self.mission

    def renew(self, mission_id: str, session_id: str, *, lease_seconds: int = 120) -> None:
        self.renewed += 1


class FakeCalls:
    def __init__(self) -> None:
        self.tasks: dict[str, asyncio.Task] = {}
        self.killed = False
        self.records = []

    async def run(self, record, work):
        if self.killed:
            raise KillEngaged("engaged")
        self.records.append(record)
        task = asyncio.ensure_future(work())
        self.tasks[record.call_id] = task
        try:
            return await task
        finally:
            self.tasks.pop(record.call_id, None)

    def in_flight(self):
        return []

    async def cancel_all(self, *, session_id=None):
        for t in list(self.tasks.values()):
            t.cancel()
        return []


class FixedPrices:
    """Every call reserves and costs exactly ``amount``; keeps admission arithmetic exact."""

    source = "test"

    def __init__(self, amount: float) -> None:
        self.amount = amount

    def has(self, model):
        return model == MODEL

    def cost(self, model, usage):
        return self.amount

    def worst_case(self, model, *, request_bytes, max_output_tokens):
        return self.amount


def ok_payload(**usage: Any) -> dict[str, Any]:
    return {
        "id": "resp_123",
        "object": "response",
        "output": [
            {"type": "reasoning", "summary": []},
            {"type": "function_call", "name": "vault_read", "arguments": json.dumps({"path": "a.md"}), "call_id": "c1"},
            {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "x" * 3000}]},
        ],
        "usage": usage or {
            "input_tokens": 1000,
            "input_tokens_details": {"cached_tokens": 200},
            "output_tokens": 500,
            "output_tokens_details": {"reasoning_tokens": 300},
        },
    }


class Upstream:
    def __init__(self, status: int = 200, payload: Any = None, exc: Exception | None = None, gate=None):
        self.status = status
        self.payload = ok_payload() if payload is None else payload
        self.exc = exc
        self.gate = gate
        self.requests: list[httpx2.Request] = []
        self.entered = asyncio.Event()

    async def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        self.entered.set()
        if self.gate is not None:
            await self.gate.wait()
        if self.exc:
            raise self.exc
        return httpx2.Response(self.status, json=self.payload)


class Harness:
    def __init__(self, tmp_path: Path, *, upstream: Upstream | None = None, prices=None, ceiling: float = 10.0,
                 budget: Budget | None = None, provider: str = "openai", key: str | None = REAL_KEY,
                 model: str = MODEL, max_output_tokens: int = 6000) -> None:
        self.settings = Settings(provider=provider, openai_api_key=key, openai_base_url="https://upstream.test/v1")
        self.settings.max_output_tokens = int(max_output_tokens)
        self.ledger = FakeLedger()
        self.sessions = FakeSessions(model)
        self.missions = FakeMissions(budget or Budget(max_cost_usd=5.0, max_turns=100))
        self.calls = FakeCalls()
        self.spend = create_spend_ledger(tmp_path / "spend.db", ceiling_usd=ceiling)
        self.prices = prices or default_prices()
        self.upstream = upstream or Upstream()
        upstream_client = httpx2.AsyncClient(transport=httpx2.MockTransport(self.upstream))
        routes = create_gateway_routes(settings=self.settings, sessions=self.sessions, missions=self.missions,
                                       spend=self.spend, prices=self.prices, calls=self.calls, ledger=self.ledger,
                                       http_client=upstream_client)
        self.app = Starlette(routes=routes)
        self.client = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=self.app), base_url="http://habitat")

    async def post(self, body: dict[str, Any] | None = None, token: str = TOKEN, **kw) -> httpx2.Response:
        body = {"model": MODEL, "input": "hello"} if body is None else body
        return await self.client.post("/v1/responses", json=body, headers={"Authorization": f"Bearer {token}"}, **kw)

    def assert_no_key_leak(self, *responses: httpx2.Response) -> None:
        for e in self.ledger.events:
            assert REAL_KEY not in e.model_dump_json()
        for r in responses:
            assert REAL_KEY not in r.text


# -- prices ------------------------------------------------------------------------------------------------
def test_price_table():
    p = default_prices()
    assert "2026-11-29" in p.source
    assert p.has("gpt-6.2-sol") and not p.has("gpt-9-unknown")
    u = Usage(input_tokens=1000, cached_input_tokens=200, output_tokens=500, reasoning_tokens=300)
    assert p.cost("gpt-6.2-sol", u) == pytest.approx((800 * 2.00 + 200 * 0.10 + 500 * 10.00) / 1e6)
    assert p.worst_case("gpt-5-mini", request_bytes=1000, max_output_tokens=100) == pytest.approx(
        (1000 * 0.25 + 100 * 2.00) / 1e6)
    with pytest.raises(KeyError):
        p.cost("gpt-9-unknown", u)
    with pytest.raises(KeyError):
        p.worst_case("gpt-9-unknown", request_bytes=1, max_output_tokens=1)


# -- spend ledger ------------------------------------------------------------------------------------------
def test_spend_ledger_reserve_settle(tmp_path):
    s = create_spend_ledger(tmp_path / "s.db", ceiling_usd=1.0)
    rid = s.reserve(mission_id="m", session_id="s", amount_usd=0.4, mission_cap_usd=0.5)
    assert s.spent() == pytest.approx(0.4)
    with pytest.raises(BudgetExceeded) as e:
        s.reserve(mission_id="m", session_id="s", amount_usd=0.2, mission_cap_usd=0.5)
    assert e.value.scope == "mission"
    assert s.settle(rid, actual_usd=0.1) == pytest.approx(0.1)
    assert s.settle(rid, actual_usd=0.3) == pytest.approx(0.1)        # idempotent
    assert s.settle(rid, actual_usd=None) == pytest.approx(0.1)
    rid2 = s.reserve(mission_id="m2", session_id="s", amount_usd=0.5, mission_cap_usd=5)
    assert s.settle(rid2, actual_usd=None) == pytest.approx(0.5)        # unknown outcome keeps reservation
    rid3 = s.reserve(mission_id="m3", session_id="s", amount_usd=0.1, mission_cap_usd=5)
    assert s.settle(rid3, actual_usd=0.2) == pytest.approx(0.2)         # over-run recorded truthfully
    with pytest.raises(BudgetExceeded) as e:
        s.reserve(mission_id="m4", session_id="s", amount_usd=0.3, mission_cap_usd=5)
    assert e.value.scope == "global"
    assert s.spent() == pytest.approx(0.8) and s.remaining() == pytest.approx(0.2) and s.ceiling() == 1.0
    assert s.spent(mission_id="m") == pytest.approx(0.1)


def test_global_ceiling_across_instances_and_threads(tmp_path):
    path = tmp_path / "shared.db"
    ledgers = [create_spend_ledger(path, ceiling_usd=1.0), create_spend_ledger(path, ceiling_usd=1.0)]
    wins: list[str] = []
    lock = threading.Lock()

    def worker(i: int) -> None:
        led = ledgers[i % 2]
        for _ in range(5):
            try:
                rid = led.reserve(mission_id=f"m{i}", session_id="s", amount_usd=0.1, mission_cap_usd=10)
                with lock:
                    wins.append(rid)
            except BudgetExceeded:
                pass

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(wins) == 10
    assert ledgers[0].spent() <= 1.0 + 1e-9
    assert ledgers[1].spent() == pytest.approx(ledgers[0].spent())


# -- gateway -----------------------------------------------------------------------------------------------
async def test_happy_path_forwards_with_real_key_and_settles_exact_cost(tmp_path):
    h = Harness(tmp_path)
    tools = [{"type": "function", "name": "vault_read", "parameters": {"type": "object"}}]
    r = await h.post({"model": MODEL, "input": "hi", "tools": tools, "tool_choice": "auto",
                      "include": ["reasoning.encrypted_content"], "max_output_tokens": 100})
    assert r.status_code == 200
    assert r.json() == ok_payload()
    [req] = h.upstream.requests
    assert str(req.url) == "https://upstream.test/v1/responses"
    assert req.headers["authorization"] == f"Bearer {REAL_KEY}"
    assert json.loads(req.content)["max_output_tokens"] == 100
    expected = (800 * 2.00 + 200 * 0.10 + 500 * 10.00) / 1e6
    assert h.spend.spent() == pytest.approx(expected)
    [settled] = h.ledger.of(K.INFERENCE_SETTLED)
    d = settled.data
    assert d["cost_usd"] == pytest.approx(expected) and d["response_id"] == "resp_123"
    assert d["usage"]["reasoning_tokens"] == 300 and d["usage"]["cached_input_tokens"] == 200
    assert d["decision"][0] == {"type": "reasoning"}
    assert d["decision"][1]["name"] == "vault_read" and "a.md" in d["decision"][1]["arguments"]
    assert len(d["decision"][2]["text"]) == 2000
    assert h.ledger.kinds() == [K.INFERENCE_RESERVED, K.INFERENCE_SETTLED]
    assert settled.session_id == "ses_1" and settled.mission_id == "mis_1"
    h.assert_no_key_leak(r)


HOSTED = ["custom", "namespace", "tool_search", "web_search", "web_search_preview", "file_search",
          "code_interpreter", "computer", "computer_use_preview", "mcp", "shell", "local_shell", "apply_patch",
          "image_generation", "programmatic_tool_calling", "something_new"]


@pytest.mark.parametrize("tool_type", HOSTED)
async def test_non_function_tools_rejected(tmp_path, tool_type):
    h = Harness(tmp_path)
    tools = [{"type": "function", "name": "ok"}, {"type": tool_type, "name": "x"}]
    r = await h.post({"model": MODEL, "input": "hi", "tools": tools})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "request.tools"
    assert r.json()["error"]["type"] == "habitat_refusal"
    assert h.upstream.requests == []
    assert h.ledger.kinds() == [K.INFERENCE_REFUSED]
    assert h.spend.spent() == 0


@pytest.mark.parametrize("body,rule", [
    ({"model": MODEL, "input": "x", "stream": True}, "request.stream"),
    ({"model": MODEL, "input": "x", "background": True}, "request.background"),
    ({"model": "gpt-5-mini", "input": "x"}, "request.model"),
    ({"input": "x"}, "request.model"),
    ({"model": MODEL, "input": "x", "tools": ["function"]}, "request.tools"),
    ({"model": MODEL, "input": "x", "tool_choice": "web_search"}, "request.tool_choice"),
    ({"model": MODEL, "input": "x", "tool_choice": {"type": "web_search_preview"}}, "request.tool_choice"),
    ({"model": MODEL, "input": "x", "tool_choice": {"type": "allowed_tools", "mode": "auto",
                                                     "tools": [{"type": "function", "name": "a"},
                                                               {"type": "mcp", "server_label": "x"}]}},
     "request.tool_choice"),
    ({"model": MODEL, "input": "x", "include": ["file_search_call.results"]}, "request.include"),
    ({"model": MODEL, "input": "x", "prompt": {"id": "pmpt_1"}}, "request.prompt"),
])
async def test_policy_refusals(tmp_path, body, rule):
    h = Harness(tmp_path)
    r = await h.post(body)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == rule
    assert h.upstream.requests == []
    [ev] = h.ledger.of(K.INFERENCE_REFUSED)
    assert ev.data["rule"] == rule


async def test_allowed_tool_choices_pass(tmp_path):
    h = Harness(tmp_path)
    for choice in ["none", "required", {"type": "function", "name": "a"},
                   {"type": "allowed_tools", "mode": "auto", "tools": [{"type": "function", "name": "a"}]}]:
        r = await h.post({"model": MODEL, "input": "x", "tool_choice": choice})
        assert r.status_code == 200, choice


async def test_unpriced_model_refused(tmp_path):
    h = Harness(tmp_path, model="gpt-9-unpriced")
    r = await h.post({"model": "gpt-9-unpriced", "input": "x"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "request.model"
    assert h.upstream.requests == []


@pytest.mark.parametrize("requested", [None, 999_999, "lots"])
async def test_max_output_tokens_capped(tmp_path, requested):
    h = Harness(tmp_path, max_output_tokens=1234)
    body: dict[str, Any] = {"model": MODEL, "input": "x"}
    if requested is not None:
        body["max_output_tokens"] = requested
    r = await h.post(body)
    assert r.status_code == 200
    assert json.loads(h.upstream.requests[0].content)["max_output_tokens"] == 1234


async def test_body_too_large(tmp_path):
    h = Harness(tmp_path)
    r = await h.post({"model": MODEL, "input": "x" * (2 * 1024 * 1024 + 10)})
    assert r.status_code == 413
    assert h.upstream.requests == []


async def test_mission_budget_exceeded(tmp_path):
    h = Harness(tmp_path, prices=FixedPrices(0.3), budget=Budget(max_cost_usd=0.5, max_turns=100))
    assert (await h.post()).status_code == 200
    r = await h.post()
    assert r.status_code == 402 and r.json()["error"]["code"] == "budget.mission"
    assert len(h.upstream.requests) == 1
    [ex] = h.ledger.of(K.BUDGET_EXHAUSTED)
    assert ex.data["scope"] == "mission" and ex.data["ceiling_usd"] == 0.5
    assert ex.data["spent_usd"] == pytest.approx(0.3)
    assert h.ledger.of(K.INFERENCE_REFUSED)[0].data["rule"] == "budget.mission"


async def test_global_ceiling_under_concurrency(tmp_path):
    gate = asyncio.Event()
    up = Upstream(gate=gate)
    h = Harness(tmp_path, upstream=up, prices=FixedPrices(0.1), ceiling=0.5,
                budget=Budget(max_cost_usd=100, max_turns=1000))

    async def release_later():
        for _ in range(200):
            await asyncio.sleep(0.005)
            if len(up.requests) >= 5:
                break
        gate.set()

    results = await asyncio.gather(*[h.post() for _ in range(25)], release_later())
    statuses = [r.status_code for r in results[:25]]
    assert statuses.count(200) == 5 and statuses.count(402) == 20
    assert len(up.requests) <= 5
    assert h.spend.spent() <= h.spend.ceiling() + 1e-9
    assert all(e.data["scope"] == "global" for e in h.ledger.of(K.BUDGET_EXHAUSTED))
    assert {r.json()["error"]["code"] for r in results[:25] if r.status_code == 402} == {"budget.global"}


@pytest.mark.parametrize("token", ["wrong", TOKEN])
async def test_unauthorized(tmp_path, token):
    h = Harness(tmp_path)
    h.sessions.revoked = token == TOKEN
    r = await h.post(token=token)
    assert r.status_code == 401
    assert h.upstream.requests == []
    m = await h.client.get("/v1/models", headers={"Authorization": f"Bearer {token}"})
    assert m.status_code == 401
    nobearer = await h.client.post("/v1/responses", json={"model": MODEL})
    assert nobearer.status_code == 401


async def test_models_lists_only_session_model(tmp_path):
    h = Harness(tmp_path)
    r = await h.client.get("/v1/models", headers={"Authorization": f"Bearer {TOKEN}"})
    assert r.status_code == 200
    assert [m["id"] for m in r.json()["data"]] == [MODEL]
    assert h.spend.spent() == 0


@pytest.mark.parametrize("provider,key", [("none", REAL_KEY), ("openai", None), ("anthropic", REAL_KEY)])
async def test_provider_unconfigured(tmp_path, provider, key):
    h = Harness(tmp_path, provider=provider, key=key)
    r = await h.post()
    assert r.status_code == 403 and r.json()["error"]["code"] == "provider.unconfigured"
    assert h.upstream.requests == []


async def test_cancelled_mid_flight_keeps_reservation(tmp_path):
    up = Upstream(gate=asyncio.Event())   # never released
    h = Harness(tmp_path, upstream=up, prices=FixedPrices(0.25))
    task = asyncio.create_task(h.post())
    await asyncio.wait_for(up.entered.wait(), 2)
    await h.calls.cancel_all()
    # Only the upstream call was cancelled (the kill switch), so the runtime gets a plain, non-retried refusal.
    r = await asyncio.wait_for(task, 2)
    assert r.status_code == 403 and r.json()["error"]["code"] == "kill.cancelled"
    [ab] = h.ledger.of(K.INFERENCE_ABORTED)
    assert ab.data["charged_usd"] == pytest.approx(0.25) and ab.data["reason"] == "cancelled"
    assert h.spend.spent() == pytest.approx(0.25)
    assert not h.ledger.of(K.INFERENCE_SETTLED)


async def test_upstream_500_keeps_reservation(tmp_path):
    h = Harness(tmp_path, upstream=Upstream(status=500, payload={"error": {"message": "boom"}}),
                prices=FixedPrices(0.2))
    r = await h.post()
    assert r.status_code == 500 and r.json() == {"error": {"message": "boom"}}
    assert h.spend.spent() == pytest.approx(0.2)
    [s] = h.ledger.of(K.INFERENCE_SETTLED)
    assert s.data["error"]["status"] == 500 and s.data["cost_usd"] == pytest.approx(0.2)


async def test_upstream_400_charges_zero_and_scrubs_key(tmp_path):
    payload = {"error": {"message": f"bad key {REAL_KEY}", "type": "invalid_request_error"}}
    h = Harness(tmp_path, upstream=Upstream(status=400, payload=payload), prices=FixedPrices(0.2))
    r = await h.post()
    assert r.status_code == 400
    assert h.spend.spent() == 0
    assert h.ledger.of(K.INFERENCE_SETTLED)[0].data["cost_usd"] == 0
    h.assert_no_key_leak(r)


async def test_transport_error_502_keeps_reservation(tmp_path):
    h = Harness(tmp_path, upstream=Upstream(exc=httpx2.ConnectError("down")), prices=FixedPrices(0.2))
    r = await h.post()
    assert r.status_code == 502
    assert h.spend.spent() == pytest.approx(0.2)
    assert h.ledger.of(K.INFERENCE_ABORTED)[0].data["charged_usd"] == pytest.approx(0.2)


async def test_kill_engaged(tmp_path):
    h = Harness(tmp_path, prices=FixedPrices(0.2))
    h.calls.killed = True
    r = await h.post()
    assert r.status_code == 403 and r.json()["error"]["code"] == "kill.engaged"
    assert h.upstream.requests == [] and h.spend.spent() == 0


async def test_turn_budget(tmp_path):
    h = Harness(tmp_path, prices=FixedPrices(0.01), budget=Budget(max_cost_usd=5, max_turns=2))
    assert (await h.post()).status_code == 200
    assert (await h.post()).status_code == 200
    r = await h.post()
    assert r.status_code == 402 and r.json()["error"]["code"] == "budget.turns"
    assert len(h.upstream.requests) == 2


async def test_refusals_never_429_and_no_key_anywhere(tmp_path):
    h = Harness(tmp_path, prices=FixedPrices(0.3), budget=Budget(max_cost_usd=0.5, max_turns=100))
    rs = [await h.post(), await h.post(), await h.post({"model": MODEL, "stream": True}),
          await h.post(token="nope")]
    assert all(r.status_code != 429 for r in rs)
    h.assert_no_key_leak(*rs)


# -- integration additions: wire-level attestation, closing response, unknown usage ------------------------
async def test_foreign_tool_name_revokes_the_session_and_nothing_is_forwarded(tmp_path):
    h = Harness(tmp_path)
    r = await h.post({"model": MODEL, "input": "hi", "tools": [
        {"type": "function", "name": "vault_read"}, {"type": "function", "name": "run_shell"}]})
    assert r.status_code == 403 and r.json()["error"]["code"] == "request.tools_foreign"
    assert h.upstream.requests == [] and h.sessions.revoked


async def test_reported_mission_is_answered_locally_at_no_cost(tmp_path):
    h = Harness(tmp_path)
    h.missions.mission.state = MissionState.REPORTED
    r = await h.post()
    assert r.status_code == 200 and r.json()["usage"]["total_tokens"] == 0
    assert h.upstream.requests == [] and h.spend.spent() == 0.0


async def test_missing_usage_keeps_the_full_reservation(tmp_path):
    h = Harness(tmp_path, upstream=Upstream(payload={"id": "resp_1", "output": []}))
    r = await h.post()
    assert r.status_code == 200
    settled = [e for e in h.ledger.events if e.kind == K.INFERENCE_SETTLED][-1]
    assert settled.data["usage_reported"] is False
    assert settled.data["cost_usd"] == settled.data["reserved_usd"] > 0


async def test_every_model_call_renews_the_mission_lease(tmp_path):
    h = Harness(tmp_path)
    await h.post()
    assert h.missions.renewed == 1
