"""Inference providers: who the gateway forwards thought to. Explicit selection only; never a fallback.

A ``Provider`` describes one upstream: its name, base URL, the env var that holds its credential (the
credential itself is never logged, stored in an event, or returned by ``describe_provider``), the wire dialect
it speaks, its model allow-list, its price table (or ``unmetered_local``), and provider-specific request
validation hooks. See docs/adr/0013-inference-providers.md.

* ``openai``             - the live-qualified default. Identical behaviour to the gateway before providers existed.
* ``openai-compatible``  - any endpoint speaking the OpenAI Responses dialect at ``HABITAT_PROVIDER_BASE_URL``.
                           Tested only against a fake upstream transport.
* ``anthropic``          - declared, NOT implemented: it needs a Responses<->Messages translation layer that does
                           not exist. Selecting it fails closed.
* ``none``               - no inference; the gateway refuses every request.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable
from urllib.parse import urlsplit

from habitat.config import Settings
from habitat.contracts import ModelPrice, PriceTable

from .prices import StaticPriceTable

DIALECT_OPENAI_RESPONSES = "openai-responses"
KNOWN_PROVIDERS = ("openai", "openai-compatible", "anthropic", "none")

# A validation hook receives the (already policed) request body and returns a refusal message, or None.
ValidationHook = Callable[[dict[str, Any]], "str | None"]

UNMETERED_SOURCE = "unmetered local inference: cost recorded as 0; the dollar ceiling does not constrain it"


class ProviderConfigError(ValueError):
    """The selected provider is misconfigured or unavailable. The habitat must refuse, never fall back."""


@dataclass(frozen=True)
class Provider:
    name: str
    base_url: str
    dialect: str = DIALECT_OPENAI_RESPONSES
    credential_env: str | None = None
    credential_required: bool = True
    models: tuple[str, ...] = ()                  # empty = the injected price table is the allow-list (openai)
    prices: PriceTable | None = None              # None = use the price table injected into the gateway
    unmetered_local: bool = False
    prices_source: str = ""
    validators: tuple[ValidationHook, ...] = field(default=())

    @property
    def metered(self) -> bool:
        return not self.unmetered_local

    def validate(self, body: dict[str, Any]) -> str | None:
        for hook in self.validators:
            problem = hook(body)
            if problem:
                return problem
        return None


def _model_allowed(models: tuple[str, ...]) -> ValidationHook:
    def hook(body: dict[str, Any]) -> str | None:
        if body.get("model") not in models:
            return f"Model {str(body.get('model'))[:64]!r} is not on this provider's allow-list."
        return None
    return hook


def _openai(settings: Settings) -> Provider:
    from .prices import _DEFAULT_SOURCE
    return Provider(
        name="openai",
        base_url=settings.openai_base_url,
        credential_env="OPENAI_API_KEY",
        credential_required=True,
        prices=None,
        prices_source=_DEFAULT_SOURCE,
    )


def _openai_compatible(settings: Settings) -> Provider:
    base = (settings.provider_base_url or "").strip()
    parts = urlsplit(base)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ProviderConfigError(
            "HABITAT_PROVIDER=openai-compatible requires HABITAT_PROVIDER_BASE_URL to be an http(s) URL "
            "(for example http://127.0.0.1:8000/v1)."
        )
    if parts.username or parts.password:
        raise ProviderConfigError("HABITAT_PROVIDER_BASE_URL must not embed credentials; use HABITAT_PROVIDER_API_KEY_ENV.")
    models = tuple(dict.fromkeys(m for m in settings.provider_models if m))
    if not models:
        raise ProviderConfigError("HABITAT_PROVIDER=openai-compatible requires HABITAT_PROVIDER_MODELS (comma list).")
    if settings.model not in models:
        raise ProviderConfigError(
            f"HABITAT_MODEL={settings.model!r} is not in HABITAT_PROVIDER_MODELS; sessions could never think."
        )
    if settings.provider_api_key_env and not settings.provider_api_key:
        raise ProviderConfigError(
            f"HABITAT_PROVIDER_API_KEY_ENV names {settings.provider_api_key_env!r}, but that variable is empty or unset."
        )
    declared = (settings.provider_price_in, settings.provider_price_cached, settings.provider_price_out)
    any_price = any(p is not None for p in declared)
    if settings.provider_unmetered and any_price:
        raise ProviderConfigError("Set either HABITAT_PROVIDER_UNMETERED=1 or HABITAT_PROVIDER_PRICE_*, not both.")
    if settings.provider_unmetered:
        zero = ModelPrice(input=0.0, cached_input=0.0, output=0.0)
        prices = StaticPriceTable({m: zero for m in models}, source=UNMETERED_SOURCE)
        source = UNMETERED_SOURCE
    else:
        if any(p is None for p in declared):
            raise ProviderConfigError(
                "HABITAT_PROVIDER=openai-compatible needs a declared price (HABITAT_PROVIDER_PRICE_IN, "
                "HABITAT_PROVIDER_PRICE_CACHED, HABITAT_PROVIDER_PRICE_OUT, US dollars per 1M tokens) or "
                "HABITAT_PROVIDER_UNMETERED=1. A price is never guessed."
            )
        if any((not math.isfinite(p)) or p < 0 for p in declared):  # type: ignore[arg-type]
            raise ProviderConfigError("HABITAT_PROVIDER_PRICE_* must be non-negative numbers.")
        pin, pcached, pout = declared
        price = ModelPrice(input=pin, cached_input=pcached, output=pout)  # type: ignore[arg-type]
        source = "declared by the operator via HABITAT_PROVIDER_PRICE_* (not verified by the habitat)"
        prices = StaticPriceTable({m: price for m in models}, source=source)
    return Provider(
        name="openai-compatible",
        base_url=base,
        credential_env=settings.provider_api_key_env,
        credential_required=bool(settings.provider_api_key_env),
        models=models,
        prices=prices,
        unmetered_local=settings.provider_unmetered,
        prices_source=source,
        validators=(_model_allowed(models),),
    )


def resolve_provider(settings: Settings) -> Provider | None:
    """The selected provider, ``None`` for ``none``, or ``ProviderConfigError`` (fail closed, clear message).

    Call this at start-up: a misconfigured provider should stop the habitat before any inhabitant is summoned.
    An ``openai`` selection without a key is reported here too; the gateway additionally refuses per request.
    """
    name = (settings.provider or "none").strip()
    if name == "none":
        return None
    if name == "openai":
        if not settings.openai_api_key:
            raise ProviderConfigError("HABITAT_PROVIDER=openai requires OPENAI_API_KEY to be set.")
        return _openai(settings)
    if name == "openai-compatible":
        return _openai_compatible(settings)
    if name == "anthropic":
        raise ProviderConfigError(
            "HABITAT_PROVIDER=anthropic is declared but not implemented: inhabitants speak the OpenAI Responses "
            "dialect, and a Responses<->Messages translation layer is required. It does not exist. "
            "See docs/adr/0013-inference-providers.md."
        )
    raise ProviderConfigError(f"Unknown HABITAT_PROVIDER {name!r}; expected one of {', '.join(KNOWN_PROVIDERS)}.")


def provider_credential(settings: Settings, provider: Provider) -> str | None:
    """The upstream credential for ``provider``. Only the gateway's forwarding path should call this."""
    if provider.name == "openai":
        return settings.openai_api_key
    return settings.provider_api_key if provider.credential_env else None


def describe_provider(settings: Settings) -> dict[str, Any]:
    """Interface-safe description of the selected provider. Never contains the key or a full URL."""
    name = (settings.provider or "none").strip()
    try:
        provider = resolve_provider(settings)
        error = None
    except ProviderConfigError as e:
        provider, error = None, str(e)
    if provider is None:
        return {
            "name": name, "dialect": None, "base_url_host": None, "models": [], "metered": None,
            "prices_source": None,
            "credential": "missing" if name in ("openai", "openai-compatible") else "not required",
            "note": error or "No inference provider: the gateway refuses every request.",
        }
    models = list(provider.models) if provider.models else [settings.model]
    if provider.credential_env:
        credential = "configured" if provider_credential(settings, provider) else "missing"
    else:
        credential = "not required"
    if provider.name == "openai":
        note = "Live-qualified default provider."
    elif provider.unmetered_local:
        note = ("openai-compatible endpoint, unmetered: cost is recorded as 0 and the dollar ceiling does not "
                "constrain it; turn and time limits still apply. Tested only against a fake upstream.")
    else:
        note = "openai-compatible endpoint with operator-declared prices. Tested only against a fake upstream."
    return {
        "name": provider.name,
        "dialect": provider.dialect,
        "base_url_host": urlsplit(provider.base_url).hostname,
        "models": models,
        "metered": provider.metered,
        "prices_source": provider.prices_source,
        "credential": credential,
        "note": note,
    }
