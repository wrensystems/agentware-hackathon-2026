"""ChainProvider: Keenable first, then Wikipedia and arXiv for search; site-specific providers for fetch."""
from __future__ import annotations

from habitat.contracts.web import Page, SearchResult, WebError, WebProvider

from ._util import bound
from .arxiv import arxiv_id
from .wikipedia import wiki_title


class ChainProvider:
    name = "chain"

    def __init__(self, primary: WebProvider, wikipedia: WebProvider, arxiv: WebProvider, direct: WebProvider):
        self._primary, self._wiki, self._arxiv, self._direct = primary, wikipedia, arxiv, direct

    async def search(self, query: str, *, max_results: int = 5) -> list[SearchResult]:
        failures: list[str] = []
        try:
            return (await self._primary.search(query, max_results=max_results))[:max_results]
        except WebError as exc:
            failures.append(f"{self._primary.name}: {exc}")
        merged: list[SearchResult] = []
        seen: set[str] = set()
        for provider in (self._wiki, self._arxiv):
            try:
                results = await provider.search(query, max_results=max_results)
            except WebError as exc:
                failures.append(f"{provider.name}: {exc}")
                continue
            for r in results:
                if r.url not in seen:
                    seen.add(r.url)
                    merged.append(r)
        if len(failures) == 3:
            raise WebError("all search providers failed: " + "; ".join(failures))
        return merged[: max(max_results, 1) * 2]

    async def fetch(self, url: str, *, max_chars: int = 12000) -> Page:
        failures: list[str] = []
        if wiki_title(url) is not None:
            order = [self._wiki]
        elif arxiv_id(url) is not None:
            order = [self._arxiv]
        else:
            order = []
        order += [self._primary, self._direct]
        for provider in order:
            try:
                page = await provider.fetch(url, max_chars=max_chars)
            except WebError as exc:
                failures.append(f"{provider.name}: {exc}")
                continue
            text, cut = bound(page.text, max_chars)
            return page.model_copy(update={"text": text, "truncated": page.truncated or cut})
        raise WebError("all fetch providers failed: " + "; ".join(failures))
