"""Web retrieval for the habitat: keyless-by-default provider chain plus an offline fixture mode."""
from __future__ import annotations

import httpx2

from habitat.config import Settings
from habitat.contracts.web import WebProvider

from ._util import TIMEOUT_SECONDS
from .arxiv import ArxivProvider
from .chain import ChainProvider
from .direct import DirectFetcher
from .fixture import FixtureProvider
from .keenable import KeenableProvider
from .wikipedia import WikipediaProvider

__all__ = ["create_web_provider", "FixtureProvider", "ChainProvider", "KeenableProvider", "WikipediaProvider",
           "ArxivProvider", "DirectFetcher"]


def create_web_provider(settings: Settings, *, http_client: "httpx2.AsyncClient | None" = None) -> WebProvider:
    mode = settings.web_provider
    if mode == "fixture":
        return FixtureProvider()
    if mode != "auto":
        raise ValueError(f"unknown web_provider {mode!r}; expected 'auto' or 'fixture'")
    client = http_client or httpx2.AsyncClient(timeout=TIMEOUT_SECONDS)
    ua = settings.user_agent
    return ChainProvider(
        KeenableProvider(client, api_key=settings.keenable_api_key),
        WikipediaProvider(client, user_agent=ua),
        ArxivProvider(client, user_agent=ua),
        DirectFetcher(client, user_agent=ua),
    )
