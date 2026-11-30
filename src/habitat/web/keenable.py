"""Keenable search/fetch. Keyless public endpoints by default; keyed endpoints when a key is configured."""
from __future__ import annotations

import asyncio

import httpx2

from habitat.contracts.web import Page, SearchResult, WebError

from ._util import TIMEOUT_SECONDS, bound, check_status, request

BASE_URL = "https://api.keenable.ai"


class KeenableProvider:
    name = "keenable"

    def __init__(self, client: httpx2.AsyncClient, *, api_key: str | None = None, retry_sleep=asyncio.sleep):
        self._client = client
        self._key = api_key or None
        self._sleep = retry_sleep

    def _target(self, op: str) -> tuple[str, dict[str, str]]:
        if self._key:
            return f"{BASE_URL}/v1/{op}", {"X-API-Key": self._key}
        return f"{BASE_URL}/v1/{op}/public", {"X-Keenable-Title": "cognitive-habitat"}

    async def _post(self, op: str, body: dict) -> dict:
        url, headers = self._target(op)
        for attempt in (0, 1):
            resp = await request(self._client, "POST", url, "keenable", json=body, headers=headers,
                                 timeout=TIMEOUT_SECONDS)
            if resp.status_code == 429:
                try:
                    wait = float(resp.headers.get("Retry-After", ""))
                except ValueError:
                    wait = None
                if attempt == 0 and wait is not None and wait <= 2:
                    await self._sleep(wait)
                    continue
                raise WebError("keenable: rate limited (429)", retryable=True, status=429)
            if resp.status_code == 402:
                raise WebError("keenable: insufficient credits (402)", retryable=False, status=402)
            check_status(resp, "keenable")
            try:
                data = resp.json()
            except ValueError as exc:
                raise WebError("keenable: invalid JSON response", retryable=True) from exc
            if not isinstance(data, dict):
                raise WebError("keenable: unexpected response shape", retryable=True)
            return data
        raise WebError("keenable: rate limited (429)", retryable=True, status=429)  # pragma: no cover

    async def search(self, query: str, *, max_results: int = 5) -> list[SearchResult]:
        n = max(1, min(50, max_results))
        data = await self._post("search", {"query": query, "max_results": n, "snippet_max_length": 400})
        out: list[SearchResult] = []
        for r in data.get("results") or []:
            if not r.get("url"):
                continue
            out.append(SearchResult(title=r.get("title") or r["url"], url=r["url"],
                                    snippet=r.get("snippet") or "", published_at=r.get("published_at"),
                                    provider=self.name))
        return out[:n]

    async def fetch(self, url: str, *, max_chars: int = 12000) -> Page:
        data = await self._post("fetch", {"urls": [url], "content": {"max_chars": max_chars}})
        results = data.get("results") or []
        if not results:
            raise WebError("keenable: empty fetch response", retryable=True)
        r = results[0]
        if r.get("error"):
            err = r["error"] if isinstance(r["error"], dict) else {}
            raise WebError(f"keenable: cannot read page ({err.get('code', 'error')}: {err.get('message', '')})",
                           retryable=True, status=err.get("status"))
        text, cut = bound(r.get("content") or "", max_chars)
        return Page(url=r.get("url") or url, title=r.get("title") or "", text=text,
                    truncated=bool(r.get("truncated")) or cut, provider=self.name)
