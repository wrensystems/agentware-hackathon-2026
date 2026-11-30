"""Wikipedia (keyless fallback). Requests are made in series with an informative User-Agent."""
from __future__ import annotations

from urllib.parse import quote, unquote, urlparse

import httpx2

from habitat.contracts.web import Page, SearchResult, WebError

from ._util import TIMEOUT_SECONDS, bound, check_status, request, strip_tags

API = "https://en.wikipedia.org/w/api.php"


def wiki_title(url: str) -> str | None:
    p = urlparse(url)
    host = (p.hostname or "").lower()
    if p.scheme not in ("http", "https") or not (host == "wikipedia.org" or host.endswith(".wikipedia.org")):
        return None
    if not p.path.startswith("/wiki/") or len(p.path) <= 6:
        return None
    return unquote(p.path[6:]).replace("_", " ")


class WikipediaProvider:
    name = "wikipedia"

    def __init__(self, client: httpx2.AsyncClient, *, user_agent: str):
        self._client = client
        self._headers = {"User-Agent": user_agent}

    async def _get(self, params: dict) -> dict:
        resp = await request(self._client, "GET", API, "wikipedia", params=params, headers=self._headers,
                             timeout=TIMEOUT_SECONDS)
        check_status(resp, "wikipedia")
        try:
            return resp.json()
        except ValueError as exc:
            raise WebError("wikipedia: invalid JSON", retryable=True) from exc

    async def search(self, query: str, *, max_results: int = 5) -> list[SearchResult]:
        data = await self._get({"action": "query", "list": "search", "srsearch": query,
                                "srlimit": max(1, min(50, max_results)), "format": "json", "formatversion": 2})
        out = []
        for hit in (data.get("query") or {}).get("search") or []:
            title = hit.get("title") or ""
            if not title:
                continue
            url = "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"), safe="_(),:")
            out.append(SearchResult(title=title, url=url, snippet=strip_tags(hit.get("snippet") or ""),
                                    provider=self.name))
        return out

    async def fetch(self, url: str, *, max_chars: int = 12000) -> Page:
        title = wiki_title(url)
        if title is None:
            raise WebError("wikipedia: not a Wikipedia article URL", retryable=False)
        data = await self._get({"action": "query", "prop": "extracts", "explaintext": 1, "titles": title,
                                "format": "json", "formatversion": 2})
        pages = (data.get("query") or {}).get("pages") or []
        if not pages or pages[0].get("missing") or not pages[0].get("extract"):
            raise WebError("wikipedia: page not found", retryable=False, status=404)
        text, cut = bound(pages[0]["extract"], max_chars)
        return Page(url=url, title=pages[0].get("title") or title, text=text, truncated=cut, provider=self.name)
