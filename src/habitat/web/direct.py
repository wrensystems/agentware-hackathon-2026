"""DirectFetcher: last-resort reader for an arbitrary public page.

SSRF defence in depth: redirects are followed manually (max 3 hops) and the host is resolved and checked before
every request. This does not defeat DNS rebinding between our check and the connection; it is a mitigation,
not a guarantee.
"""
from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
from html.parser import HTMLParser
from typing import Awaitable, Callable
from urllib.parse import urljoin, urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import httpx2

from habitat.contracts.web import Page, WebError
from habitat.governance.egress import _ip_blocked

from ._util import TIMEOUT_SECONDS, bound

MAX_BYTES = 2 * 1024 * 1024
MAX_HOPS = 3
MAX_LINKS = 50
ALLOWED_TYPES = ("text/html", "application/xhtml+xml", "text/plain")

Resolver = Callable[[str], Awaitable[list[str]]]


async def default_resolver(host: str) -> list[str]:
    infos = await asyncio.to_thread(socket.getaddrinfo, host, None, type=socket.SOCK_STREAM)
    return [info[4][0] for info in infos]


def _blocked(addr: str) -> bool:
    # The same rule as policy and the capability (non-global, embedded IPv4 in 6to4/Teredo/mapped forms), so a
    # redirect hop is held to the same standard as the first request.
    return _ip_blocked(ipaddress.ip_address(addr.split("%", 1)[0]))


class _Text(HTMLParser):
    """Fallback readable-text extractor that also collects anchors."""

    _SKIP = {"script", "style", "noscript", "template"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.links: list[str] = []
        self.title = ""
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in self._SKIP:
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)

    def handle_endtag(self, tag):
        if tag in self._SKIP and self._skip:
            self._skip -= 1
        elif tag == "title":
            self._in_title = False
        elif tag in ("p", "div", "br", "li", "h1", "h2", "h3", "tr"):
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            self.parts.append(data)


class DirectFetcher:
    name = "direct"

    def __init__(self, client: httpx2.AsyncClient, *, user_agent: str, resolver: Resolver = default_resolver):
        self._client = client
        self._ua = user_agent
        self._resolver = resolver
        self._robots: dict[str, RobotFileParser | None] = {}

    async def search(self, query: str, *, max_results: int = 5):
        raise WebError("direct: fetch-only provider", retryable=False)

    async def _check_host(self, url: str) -> None:
        p = urlparse(url)
        if p.scheme not in ("http", "https") or not p.hostname:
            raise WebError("direct: only http(s) URLs are allowed", retryable=False)
        try:
            addrs = await self._resolver(p.hostname)
        except OSError as exc:
            raise WebError(f"direct: cannot resolve host ({type(exc).__name__})", retryable=True) from exc
        if not addrs:
            raise WebError("direct: host did not resolve", retryable=True)
        try:
            bad = any(_blocked(a) for a in addrs)
        except ValueError as exc:
            raise WebError("direct: unparseable address", retryable=False) from exc
        if bad:
            raise WebError("direct: refusing non-public address", retryable=False)

    async def _robots_allows(self, url: str) -> bool:
        p = urlparse(url)
        origin = f"{p.scheme}://{p.netloc}"
        if origin not in self._robots:
            parser: RobotFileParser | None = None
            try:
                robots_url = origin + "/robots.txt"
                await self._check_host(robots_url)
                resp = await self._client.get(robots_url, headers={"User-Agent": self._ua},
                                              timeout=TIMEOUT_SECONDS, follow_redirects=False)
                if resp.status_code == 200:
                    parser = RobotFileParser()
                    parser.parse(resp.text.splitlines())
                elif resp.status_code in (401, 403):
                    parser = RobotFileParser()
                    parser.disallow_all = True
            except (httpx2.HTTPError, WebError):
                parser = None
            self._robots[origin] = parser
        parser = self._robots[origin]
        return True if parser is None else parser.can_fetch(self._ua, url)

    async def _get_capped(self, url: str) -> tuple[httpx2.Response, bytes]:
        try:
            async with self._client.stream("GET", url, headers={"User-Agent": self._ua},
                                           timeout=TIMEOUT_SECONDS, follow_redirects=False) as resp:
                if 300 <= resp.status_code < 400:
                    return resp, b""
                if resp.status_code >= 400:
                    raise WebError(f"direct: HTTP {resp.status_code}", retryable=resp.status_code >= 500,
                                   status=resp.status_code)
                ctype = resp.headers.get("content-type", "").split(";")[0].strip().lower()
                if ctype not in ALLOWED_TYPES:
                    raise WebError(f"direct: unsupported content type {ctype or 'unknown'}", retryable=False)
                buf = bytearray()
                async for chunk in resp.aiter_bytes():
                    buf += chunk
                    if len(buf) >= MAX_BYTES:
                        del buf[MAX_BYTES:]
                        break
                return resp, bytes(buf)
        except httpx2.TimeoutException as exc:
            raise WebError("direct: timeout", retryable=True) from exc
        except httpx2.HTTPError as exc:
            raise WebError(f"direct: network error ({type(exc).__name__})", retryable=True) from exc

    async def fetch(self, url: str, *, max_chars: int = 12000) -> Page:
        current = url
        for hop in range(MAX_HOPS + 1):
            await self._check_host(current)
            if not await self._robots_allows(current):
                raise WebError("direct: disallowed by robots.txt", retryable=False)
            resp, body = await self._get_capped(current)
            if 300 <= resp.status_code < 400:
                loc = resp.headers.get("location")
                if not loc or hop == MAX_HOPS:
                    raise WebError("direct: too many or invalid redirects", retryable=False)
                current = urljoin(current, loc)
                continue
            break
        html = body.decode(resp.encoding or "utf-8", errors="replace")
        text, title, links = await asyncio.to_thread(self._extract, html, current)
        if not text:
            raise WebError("direct: no readable text", retryable=False)
        text, cut = bound(text, max_chars)
        return Page(url=current, title=title, text=text, truncated=cut, links=links, provider=self.name)

    @staticmethod
    def _extract(html: str, base: str) -> tuple[str, str, list[str]]:
        fallback = _Text()
        try:
            fallback.feed(html)
        except Exception:  # malformed markup: use whatever was collected
            pass
        text = ""
        try:
            import trafilatura

            text = trafilatura.extract(html) or ""
        except Exception:
            text = ""
        if not text:
            text = re.sub(r"[ \t]+", " ", "".join(fallback.parts))
            text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
        links: list[str] = []
        for href in fallback.links:
            absolute = urljoin(base, href.strip())
            pu = urlparse(absolute)
            if pu.scheme in ("http", "https") and pu.netloc:
                absolute = urlunparse(pu._replace(fragment=""))
                if absolute not in links:
                    links.append(absolute)
            if len(links) >= MAX_LINKS:
                break
        return text, re.sub(r"\s+", " ", fallback.title).strip(), links
