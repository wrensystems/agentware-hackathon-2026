"""Small helpers shared by the web providers."""
from __future__ import annotations

import html as _html
import re

import httpx2

from habitat.contracts.web import WebError

TIMEOUT_SECONDS = 20.0
_TAG = re.compile(r"<[^>]+>")


def bound(text: str, max_chars: int) -> tuple[str, bool]:
    if len(text) <= max_chars:
        return text, False
    return text[:max_chars], True


def strip_tags(html: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(_TAG.sub("", html))).strip()


async def request(client: httpx2.AsyncClient, method: str, url: str, who: str, **kw) -> httpx2.Response:
    """One HTTP call; transport failures become retryable ``WebError`` (never includes headers/keys)."""
    try:
        return await client.request(method, url, **kw)
    except httpx2.TimeoutException as exc:
        raise WebError(f"{who}: timeout", retryable=True) from exc
    except httpx2.HTTPError as exc:
        raise WebError(f"{who}: network error ({type(exc).__name__})", retryable=True) from exc


def check_status(resp: httpx2.Response, who: str) -> None:
    if resp.status_code >= 500:
        raise WebError(f"{who}: server error {resp.status_code}", retryable=True, status=resp.status_code)
    if resp.status_code >= 400:
        raise WebError(f"{who}: HTTP {resp.status_code}", retryable=resp.status_code == 429, status=resp.status_code)
