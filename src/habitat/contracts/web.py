"""Web retrieval providers. The habitat talks to a *chain* of these; no partner key is ever required."""
from __future__ import annotations

from datetime import datetime
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, Field

from .common import utcnow


class SearchResult(BaseModel):
    title: str
    url: str
    snippet: str = ""
    published_at: str | None = None
    provider: str


class Page(BaseModel):
    url: str
    title: str = ""
    text: str                         # readable text / light markdown, bounded
    truncated: bool = False
    links: list[str] = Field(default_factory=list)
    provider: str
    retrieved_at: datetime = Field(default_factory=utcnow)


class WebError(Exception):
    """Expected provider failure. ``retryable`` tells the chain whether to try the next provider."""

    def __init__(self, message: str, *, retryable: bool = True, status: int | None = None):
        super().__init__(message)
        self.retryable = retryable
        self.status = status


@runtime_checkable
class WebProvider(Protocol):
    name: str                         # "keenable", "wikipedia", "arxiv", "fixture", "chain"

    async def search(self, query: str, *, max_results: int = 5) -> list[SearchResult]:
        """Raises ``WebError`` on failure. Must honour cancellation (plain awaits on the HTTP client)."""
        ...

    async def fetch(self, url: str, *, max_chars: int = 12000) -> Page:
        """Raises ``WebError`` on failure. GET only. Never follows a redirect to a non-http(s) scheme."""
        ...
