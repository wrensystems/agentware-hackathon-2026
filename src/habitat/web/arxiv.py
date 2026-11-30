"""arXiv (keyless fallback for papers). One request per interval (default 3 s) on one connection."""
from __future__ import annotations

import asyncio
import re
import time
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

import httpx2

from habitat.contracts.web import Page, SearchResult, WebError

from ._util import TIMEOUT_SECONDS, bound, check_status, request

API = "https://export.arxiv.org/api/query"
_NS = {"a": "http://www.w3.org/2005/Atom"}


def arxiv_id(url: str) -> str | None:
    p = urlparse(url)
    host = (p.hostname or "").lower()
    if p.scheme not in ("http", "https") or host not in ("arxiv.org", "www.arxiv.org"):
        return None
    if not p.path.startswith("/abs/") or len(p.path) <= 5:
        return None
    return p.path[5:]


def _ws(s: str | None) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


class ArxivProvider:
    name = "arxiv"

    def __init__(self, client: httpx2.AsyncClient, *, user_agent: str, min_interval: float = 3.0,
                 clock=time.monotonic, sleep=asyncio.sleep):
        self._client = client
        self._headers = {"User-Agent": user_agent}
        self._interval = min_interval
        self._clock = clock
        self._sleep = sleep
        self._lock = asyncio.Lock()
        self._last: float | None = None

    async def _get(self, params: dict) -> ET.Element:
        async with self._lock:
            if self._last is not None:
                wait = self._interval - (self._clock() - self._last)
                if wait > 0:
                    await self._sleep(wait)
            try:
                resp = await request(self._client, "GET", API, "arxiv", params=params, headers=self._headers,
                                     timeout=TIMEOUT_SECONDS)
            finally:
                self._last = self._clock()
        check_status(resp, "arxiv")
        try:
            return ET.fromstring(resp.content)
        except ET.ParseError as exc:
            raise WebError("arxiv: invalid Atom XML", retryable=True) from exc

    @staticmethod
    def _entries(root: ET.Element):
        for e in root.findall("a:entry", _NS):
            yield (_ws(e.findtext("a:title", "", _NS)), _ws(e.findtext("a:id", "", _NS)),
                   _ws(e.findtext("a:summary", "", _NS)), _ws(e.findtext("a:published", "", _NS)) or None)

    async def search(self, query: str, *, max_results: int = 5) -> list[SearchResult]:
        root = await self._get({"search_query": f"all:{query}", "max_results": max(1, min(50, max_results))})
        out = []
        for title, url, summary, published in self._entries(root):
            if url and title:
                out.append(SearchResult(title=title, url=url, snippet=summary[:400], published_at=published,
                                        provider=self.name))
        return out

    async def fetch(self, url: str, *, max_chars: int = 12000) -> Page:
        aid = arxiv_id(url)
        if aid is None:
            raise WebError("arxiv: not an arxiv.org/abs URL", retryable=False)
        root = await self._get({"id_list": aid})
        for title, _id, summary, _pub in self._entries(root):
            if title and summary:
                text, cut = bound(f"{title}\n\n{summary}", max_chars)
                return Page(url=url, title=title, text=text, truncated=cut, provider=self.name)
        raise WebError("arxiv: paper not found", retryable=False, status=404)
