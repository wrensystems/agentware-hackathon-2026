"""FixtureProvider: a deterministic, fully offline, clearly labelled synthetic corpus. Simulation, not the web."""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

from habitat.contracts.web import Page, SearchResult, WebError

from ._util import bound

FIXTURE_DIR = Path(__file__).parent / "fixtures"
_WORD = re.compile(r"[a-z0-9@]+")


def _tokens(s: str) -> set[str]:
    return set(_WORD.findall(s.lower()))


class FixtureProvider:
    name = "fixture"

    def __init__(self, corpus_dir: Path | str | None = None):
        self._pages: dict[str, dict] = {}
        for f in sorted(Path(corpus_dir or FIXTURE_DIR).glob("*.json")):
            page = json.loads(f.read_text(encoding="utf-8"))
            self._pages[page["url"]] = page

    def _score(self, query: str, page: dict) -> int:
        q = _tokens(query)
        return 2 * len(q & _tokens(" ".join(page.get("keywords", [])))) + len(q & _tokens(page["title"]))

    async def search(self, query: str, *, max_results: int = 5) -> list[SearchResult]:
        scored = [(self._score(query, p), url, p) for url, p in self._pages.items()]
        scored = [s for s in scored if s[0] > 0]
        scored.sort(key=lambda s: (-s[0], s[1]))
        return [SearchResult(title=p["title"], url=url, snippet=p["text"][:200], published_at=p.get("published_at"),
                             provider=self.name)
                for _, url, p in scored[: max(1, max_results)]]

    async def fetch(self, url: str, *, max_chars: int = 12000) -> Page:
        page = self._pages.get(url)
        if page is None:
            raise WebError(f"fixture: no such page {url}", retryable=False, status=404)
        delay = page.get("delay_ms")
        if delay:
            await asyncio.sleep(delay / 1000)
        text, cut = bound(page["text"], max_chars)
        return Page(url=url, title=page["title"], text=text, truncated=cut, links=list(page.get("links", [])),
                    provider=self.name)
