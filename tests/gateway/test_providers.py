"""Inference providers: explicit selection, fail-closed configuration, no fallback, and every gateway guarantee
re-checked for the ``openai-compatible`` provider. Offline: the upstream is a MockTransport, never a real server."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx2
import pytest
from starlette.applications import Starlette

from habitat.config import Settings
from habitat.contracts import Budget, K
from habitat.gateway import (
    ProviderConfigError,
    create_gateway_routes,
    create_spend_ledger,
    default_prices,
    describe_provider,
    resolve_provider,
)
from test_gateway import REAL_KEY, TOKEN, FakeCalls, FakeLedger, FakeMissions, FakeSessions, Upstream

LOCAL_MODEL = "local-model-7b"
LOCAL_KEY = "lk" + "-" + "localtest" + "Z" * 20
KEY_ENV = "HABITAT_TEST_LOCAL_KEY"


def compat_settings(**kw: Any) -> Settings:
    s = Settings(provider="openai-compatible", openai_api_key=REAL_KEY, openai_base_url="https://upstream.test/v1")
    s.model = LOCAL_MODEL
    s.provider_base_url = "http://127.0.0.1:9999/v1"
    s.provider_models = [LOCAL_MODEL, "other-model"]
    s.provider_price_in, s.provider_price_cached, s.provider_price_out = 0.0, 0.0, 100.0
    s.provider_api_key_env = KEY_ENV
    s.provider_api_key = LOCAL_KEY
    s.max_output_tokens = 1000          # worst case = 1000 * 100 / 1e6 = 0.1 USD per call
    for k, v in kw.items():
        setattr(s, k, v)
    return s


class CompatHarness:
    def __init__(self, tmp_path: Path, settings: Settings, *, upstream: Upstream | None = None,
                 ceiling: float = 10.0, budget: Budget | None = None) -> None:
        self.settings = settings
        self.ledger = FakeLedger()
        self.sessions = FakeSessions(settings.model)
        self.missions = FakeMissions(budget or Budget(max_cost_usd=5.0, max_turns=100))
        self.calls = FakeCalls()
        self.spend = create_spend_ledger(tmp_path / "spend.db", ceiling_usd=ceiling)
        self.upstream = upstream or Upstream()
        client = httpx2.AsyncClient(transport=httpx2.MockTransport(self.upstream))
        routes = create_gateway_routes(settings=settings, sessions=self.sessions, missions=self.missions,
                                       spend=self.spend, prices=default_prices(), calls=self.calls,
                                       ledger=self.ledger, http_client=client)
        self.client = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=Starlette(routes=routes)),
                                         base_url="http://habitat")

    async def post(self, body: dict[str, Any] | None = None) -> httpx2.Response:
        body = {"model": self.settings.model, "input": "hello"} if body is None else body
        return await self.client.post("/v1/responses", json=body, headers={"Authorization": f"Bearer {TOKEN}"})

    def assert_no_key_leak(self, *responses: httpx2.Response) -> None:
        for e in self.ledger.events:
            dumped = e.model_dump_json()
            assert LOCAL_KEY not in dumped and REAL_KEY not in dumped
        for r in responses:
            assert LOCAL_KEY not in r.text and REAL_KEY not in r.text


# -- resolution and fail-closed configuration --------------------------------------------------------------
def test_openai_provider_resolves_with_identical_defaults():
    s = Settings(provider="openai", openai_api_key=REAL_KEY)
    p = resolve_provider(s)
    assert p.name == "openai" and p.dialect == "openai-responses" and p.base_url == "https://api.openai.com/v1"
    assert p.prices is None and p.metered and p.credential_env == "OPENAI_API_KEY"
    assert resolve_provider(Settings(provider="none")) is None


@pytest.mark.parametrize("changes,fragment", [
    ({"provider_base_url": None}, "HABITAT_PROVIDER_BASE_URL"),
    ({"provider_base_url": "ftp://x/v1"}, "HABITAT_PROVIDER_BASE_URL"),
    ({"provider_base_url": "http://u:p@host/v1"}, "must not embed credentials"),
    ({"provider_models": []}, "HABITAT_PROVIDER_MODELS"),
    ({"model": "gpt-6.2-sol"}, "not in HABITAT_PROVIDER_MODELS"),
    ({"provider_api_key": None}, KEY_ENV),
    ({"provider_price_out": None}, "price is never guessed"),
    ({"provider_price_in": -1.0}, "non-negative"),
    ({"provider_price_in": float("nan")}, "non-negative"),
    ({"provider_unmetered": True}, "not both"),
])
def test_openai_compatible_misconfiguration_fails_closed(changes, fragment):
    with pytest.raises(ProviderConfigError, ) as e:
        resolve_provider(compat_settings(**changes))
    assert fragment in str(e.value)


def test_anthropic_is_declared_but_refused_at_start():
    with pytest.raises(ProviderConfigError) as e:
        resolve_provider(Settings(provider="anthropic", openai_api_key=REAL_KEY))
    assert "translation layer" in str(e.value) and "does not exist" in str(e.value)


def test_unknown_provider_and_openai_without_key_fail_closed():
    with pytest.raises(ProviderConfigError, match="Unknown"):
        resolve_provider(Settings(provider="mystery"))
    with pytest.raises(ProviderConfigError, match="OPENAI_API_KEY"):
        resolve_provider(Settings(provider="openai"))


def test_from_env_reads_provider_settings(monkeypatch, tmp_path):
    for k, v in {"HABITAT_PROVIDER": "openai-compatible", "HABITAT_PROVIDER_BASE_URL": "http://127.0.0.1:8000/v1",
                 "HABITAT_PROVIDER_MODELS": f"{LOCAL_MODEL}, b", "HABITAT_MODEL": LOCAL_MODEL,
                 "HABITAT_PROVIDER_API_KEY_ENV": KEY_ENV, KEY_ENV: LOCAL_KEY,
                 "HABITAT_PROVIDER_UNMETERED": "1"}.items():
        monkeypatch.setenv(k, v)
    s = Settings.from_env(dotenv=None)
    assert s.provider_models == [LOCAL_MODEL, "b"] and s.provider_api_key == LOCAL_KEY and s.provider_unmetered
    assert LOCAL_KEY not in repr(s)
    p = resolve_provider(s)
    assert p.unmetered_local and not p.metered


# -- describe_provider ---------------------------------------------------------------------------------------
def test_describe_provider_never_exposes_key_or_full_url():
    d = describe_provider(compat_settings(provider_base_url="http://127.0.0.1:9999/v1/secretpath"))
    assert d["name"] == "openai-compatible" and d["dialect"] == "openai-responses"
    assert d["base_url_host"] == "127.0.0.1" and d["models"] == [LOCAL_MODEL, "other-model"]
    assert d["metered"] is True and d["credential"] == "configured" and "declared" in d["prices_source"]
    text = json.dumps(d)
    assert LOCAL_KEY not in text and REAL_KEY not in text and "secretpath" not in text

    u = describe_provider(compat_settings(provider_price_in=None, provider_price_cached=None,
                                          provider_price_out=None, provider_unmetered=True,
                                          provider_api_key_env=None, provider_api_key=None))
    assert u["metered"] is False and u["credential"] == "not required" and "dollar ceiling" in u["note"]

    o = describe_provider(Settings(provider="openai", openai_api_key=REAL_KEY))
    assert o["name"] == "openai" and o["credential"] == "configured" and o["base_url_host"] == "api.openai.com"
    assert REAL_KEY not in json.dumps(o)
    assert describe_provider(Settings(provider="openai"))["credential"] == "missing"
    a = describe_provider(Settings(provider="anthropic"))
    assert a["dialect"] is None and "translation layer" in a["note"]
    assert describe_provider(Settings(provider="none"))["credential"] == "not required"


# -- the gateway with the openai-compatible provider ----------------------------------------------------------
async def test_compat_forwards_to_its_own_endpoint_with_its_own_key(tmp_path):
    h = CompatHarness(tmp_path, compat_settings())
    r = await h.post({"model": LOCAL_MODEL, "input": "hello",
                      "tools": [{"type": "function", "name": "vault_read", "parameters": {}}]})
    assert r.status_code == 200
    [req] = h.upstream.requests
    assert str(req.url) == "http://127.0.0.1:9999/v1/responses"
    assert req.headers["authorization"] == f"Bearer {LOCAL_KEY}"
    assert REAL_KEY not in str(req.headers)             # the OpenAI key is never sent to another provider
    reserved, settled = h.ledger.of(K.INFERENCE_RESERVED)[0], h.ledger.of(K.INFERENCE_SETTLED)[0]
    assert reserved.data["provider"] == settled.data["provider"] == "openai-compatible"
    assert reserved.data["reserved_usd"] == pytest.approx(0.1)
    assert settled.data["cost_usd"] == pytest.approx(500 * 100 / 1e6)   # settled from reported usage
    assert h.spend.spent() == pytest.approx(0.05)
    h.assert_no_key_leak(r)


async def test_compat_without_key_env_sends_no_authorization(tmp_path):
    h = CompatHarness(tmp_path, compat_settings(provider_api_key_env=None, provider_api_key=None))
    assert (await h.post()).status_code == 200
    assert "authorization" not in h.upstream.requests[0].headers


async def test_compat_enforces_function_tools_and_allow_list(tmp_path):
    h = CompatHarness(tmp_path, compat_settings())
    r = await h.post({"model": LOCAL_MODEL, "input": "x", "tools": [{"type": "web_search"}]})
    assert r.status_code == 403 and r.json()["error"]["code"] == "request.tools"
    r = await h.post({"model": "gpt-6.2-sol", "input": "x"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "request.model"
    assert h.upstream.requests == []


async def test_compat_upstream_error_is_scrubbed_of_its_key(tmp_path):
    h = CompatHarness(tmp_path, compat_settings(), upstream=Upstream(status=401, payload={"error": f"bad {LOCAL_KEY}"}))
    r = await h.post()
    assert r.status_code == 401
    h.assert_no_key_leak(r)
    assert h.ledger.of(K.INFERENCE_SETTLED)[0].data["provider"] == "openai-compatible"


async def test_compat_ceiling_holds_under_concurrency(tmp_path):
    gate = asyncio.Event()
    up = Upstream(gate=gate)
    h = CompatHarness(tmp_path, compat_settings(), upstream=up, ceiling=0.5,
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


async def test_compat_cancellation_on_kill(tmp_path):
    up = Upstream(gate=asyncio.Event())
    h = CompatHarness(tmp_path, compat_settings(), upstream=up)
    task = asyncio.create_task(h.post())
    await asyncio.wait_for(up.entered.wait(), 2)
    await h.calls.cancel_all()
    r = await asyncio.wait_for(task, 2)
    assert r.status_code == 403 and r.json()["error"]["code"] == "kill.cancelled"
    [ab] = h.ledger.of(K.INFERENCE_ABORTED)
    assert ab.data["provider"] == "openai-compatible" and ab.data["charged_usd"] == pytest.approx(0.1)

    h.calls.killed = True
    r = await h.post()
    assert r.status_code == 403 and r.json()["error"]["code"] == "kill.engaged"


async def test_unmetered_records_zero_labelled_and_still_counts_turns(tmp_path):
    s = compat_settings(provider_price_in=None, provider_price_cached=None, provider_price_out=None,
                        provider_unmetered=True)
    h = CompatHarness(tmp_path, s, ceiling=0.0, budget=Budget(max_cost_usd=0.0, max_turns=2))
    assert (await h.post()).status_code == 200
    assert (await h.post()).status_code == 200
    r = await h.post()
    assert r.status_code == 402 and r.json()["error"]["code"] == "budget.turns"
    assert len(h.upstream.requests) == 2
    for e in h.ledger.of(K.INFERENCE_RESERVED) + h.ledger.of(K.INFERENCE_SETTLED):
        assert e.data["metered"] is False and "unmetered local inference" in e.data["metering"]
    assert all(e.data["cost_usd"] == 0 for e in h.ledger.of(K.INFERENCE_SETTLED))
    assert h.spend.spent() == 0


# -- no fallback, ever ---------------------------------------------------------------------------------------
async def test_no_fallback_when_selected_provider_is_misconfigured(tmp_path):
    # The OpenAI key and base URL are configured, but the selected provider is broken: refuse, never reroute.
    h = CompatHarness(tmp_path, compat_settings(provider_api_key=None))
    r = await h.post()
    assert r.status_code == 403 and r.json()["error"]["code"] == "provider.unconfigured"
    assert h.upstream.requests == []


async def test_no_fallback_when_selected_provider_is_unreachable(tmp_path):
    up = Upstream(exc=httpx2.ConnectError("refused"))
    h = CompatHarness(tmp_path, compat_settings(), upstream=up)
    r = await h.post()
    assert r.status_code == 502 and r.json()["error"]["code"] == "upstream.unreachable"
    assert [str(q.url) for q in up.requests] == ["http://127.0.0.1:9999/v1/responses"]   # one attempt, same host
    assert h.ledger.of(K.INFERENCE_ABORTED)[0].data["provider"] == "openai-compatible"


async def test_anthropic_selected_never_reaches_any_upstream(tmp_path):
    h = CompatHarness(tmp_path, compat_settings(provider="anthropic"))
    r = await h.post()
    assert r.status_code == 403 and r.json()["error"]["code"] == "provider.unconfigured"
    assert h.upstream.requests == []
