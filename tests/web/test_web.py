"""Offline tests for habitat.web. Every HTTP call goes to httpx2.MockTransport; nothing touches the network."""
from __future__ import annotations

import asyncio
import json
import time

import httpx2
import pytest

from habitat.config import Settings
from habitat.contracts.web import WebError, WebProvider
from habitat.web import ChainProvider, FixtureProvider, create_web_provider
from habitat.web.arxiv import ArxivProvider
from habitat.web.direct import DirectFetcher
from habitat.web.keenable import KeenableProvider
from habitat.web.wikipedia import WikipediaProvider

UA = "test-agent/1.0 (+mailto:nobody@example.org)"
KEY = "fake" + "-" + "k" * 24  # built at runtime; not a real credential


def client_for(handler) -> httpx2.AsyncClient:
    return httpx2.AsyncClient(transport=httpx2.MockTransport(handler))


# ---------------------------------------------------------------- Keenable

SEARCH_OK = {"query": "q", "mode": "m", "results": [
    {"title": "A", "url": "https://a.example.org/", "snippet": "snip", "published_at": "2024-01-01", "acquired_at": "x"},
    {"title": "B", "url": "https://b.example.org/", "acquired_at": "x"},
]}


async def test_keenable_keyless_uses_public_paths_and_title_header():
    seen = []

    def handler(req: httpx2.Request):
        seen.append(req)
        return httpx2.Response(200, json=SEARCH_OK)

    p = KeenableProvider(client_for(handler))
    res = await p.search("hello", max_results=3)
    r = seen[0]
    assert r.url.path == "/v1/search/public" and r.method == "POST"
    assert r.headers["X-Keenable-Title"] == "cognitive-habitat"
    assert "X-API-Key" not in r.headers
    assert json.loads(r.content) == {"query": "hello", "max_results": 3, "snippet_max_length": 400}
    assert [x.provider for x in res] == ["keenable", "keenable"]
    assert res[1].snippet == "" and res[1].published_at is None  # missing snippet tolerated
    assert res[0].published_at == "2024-01-01"


async def test_keenable_keyed_uses_keyed_paths_and_never_leaks_key():
    seen = []

    def handler(req):
        seen.append(req)
        return httpx2.Response(500, text="boom " + KEY)

    p = KeenableProvider(client_for(handler), api_key=KEY)
    with pytest.raises(WebError) as ei:
        await p.search("x")
    assert seen[0].url.path == "/v1/search" and seen[0].headers["X-API-Key"] == KEY
    assert "X-Keenable-Title" not in seen[0].headers
    assert KEY not in str(ei.value)
    assert ei.value.retryable

    seen.clear()
    with pytest.raises(WebError):
        await p.fetch("https://x.example.org/")
    assert seen[0].url.path == "/v1/fetch"


async def test_keenable_fetch_parses_and_per_url_error():
    def handler(req):
        body = json.loads(req.content)
        assert body == {"urls": ["https://ok.example.org/"], "content": {"max_chars": 50}} or "bad" in body["urls"][0]
        if "bad" in body["urls"][0]:
            return httpx2.Response(200, json={"results": [
                {"url": body["urls"][0], "error": {"status": 404, "code": "not_found", "message": "gone"}}]})
        return httpx2.Response(200, json={"results": [
            {"url": "https://ok.example.org/", "title": "T", "content": "x" * 80, "truncated": False}]})

    p = KeenableProvider(client_for(handler))
    page = await p.fetch("https://ok.example.org/", max_chars=50)
    assert page.provider == "keenable" and page.title == "T"
    assert len(page.text) == 50 and page.truncated
    with pytest.raises(WebError, match="not_found"):
        await p.fetch("https://bad.example.org/")


async def test_keenable_429_long_retry_after_raises_retryable():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx2.Response(429, headers={"Retry-After": "30"})

    with pytest.raises(WebError) as ei:
        await KeenableProvider(client_for(handler)).search("x")
    assert ei.value.retryable and ei.value.status == 429 and len(calls) == 1


async def test_keenable_429_short_retry_after_retries_once():
    calls, slept = [], []

    def handler(req):
        calls.append(1)
        if len(calls) == 1:
            return httpx2.Response(429, headers={"Retry-After": "1"})
        return httpx2.Response(200, json=SEARCH_OK)

    async def fake_sleep(s):
        slept.append(s)

    p = KeenableProvider(client_for(handler), retry_sleep=fake_sleep)
    assert len(await p.search("x")) == 2 and slept == [1.0] and len(calls) == 2

    def always_429(req):
        return httpx2.Response(429, headers={"Retry-After": "1"})

    with pytest.raises(WebError):
        await KeenableProvider(client_for(always_429), retry_sleep=fake_sleep).search("x")


async def test_keenable_402_is_non_retryable_and_timeout_is_retryable():
    with pytest.raises(WebError) as ei:
        await KeenableProvider(client_for(lambda r: httpx2.Response(402, json={"error": "insufficient_credits"}))
                               ).search("x")
    assert not ei.value.retryable and ei.value.status == 402

    def timeout(req):
        raise httpx2.ReadTimeout("slow", request=req)

    with pytest.raises(WebError) as ei:
        await KeenableProvider(client_for(timeout)).search("x")
    assert ei.value.retryable


# ---------------------------------------------------------------- Wikipedia

async def test_wikipedia_search_strips_html_and_sends_user_agent():
    seen = []

    def handler(req):
        seen.append(req)
        return httpx2.Response(200, json={"query": {"search": [
            {"title": "Okapi BM25", "snippet": 'a <span class="searchmatch">ranking</span> &amp; function'}]}})

    res = await WikipediaProvider(client_for(handler), user_agent=UA).search("bm25", max_results=2)
    assert seen[0].headers["User-Agent"] == UA
    assert seen[0].url.params["srsearch"] == "bm25" and seen[0].url.params["srlimit"] == "2"
    assert res[0].snippet == "a ranking & function"
    assert res[0].url == "https://en.wikipedia.org/wiki/Okapi_BM25" and res[0].provider == "wikipedia"


async def test_wikipedia_fetch():
    def handler(req):
        assert req.url.params["titles"] == "Okapi BM25"
        return httpx2.Response(200, json={"query": {"pages": [{"title": "Okapi BM25", "extract": "hello world"}]}})

    p = WikipediaProvider(client_for(handler), user_agent=UA)
    page = await p.fetch("https://en.wikipedia.org/wiki/Okapi_BM25")
    assert page.text == "hello world" and page.provider == "wikipedia"
    with pytest.raises(WebError):
        await p.fetch("https://example.org/wiki/Okapi_BM25")


# ---------------------------------------------------------------- arXiv

ATOM = """<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom">
 <entry><id>http://arxiv.org/abs/2401.00001v1</id><published>2024-01-01T00:00:00Z</published>
 <title>A  Paper
 Title</title><summary>  An abstract
 here. </summary></entry>
</feed>"""


async def test_arxiv_parsing_and_fetch():
    seen = []

    def handler(req):
        seen.append(req)
        return httpx2.Response(200, text=ATOM)

    clock = [0.0]

    async def fake_sleep(s):
        clock[0] += s

    p = ArxivProvider(client_for(handler), user_agent=UA, clock=lambda: clock[0], sleep=fake_sleep)
    res = await p.search("bm25")
    assert res[0].title == "A Paper Title" and res[0].url == "http://arxiv.org/abs/2401.00001v1"
    assert res[0].snippet == "An abstract here." and res[0].provider == "arxiv"
    assert seen[0].url.params["search_query"] == "all:bm25"
    page = await p.fetch("https://arxiv.org/abs/2401.00001")
    assert page.text == "A Paper Title\n\nAn abstract here." and seen[1].url.params["id_list"] == "2401.00001"
    with pytest.raises(WebError):
        await p.fetch("https://example.org/abs/1")


async def test_arxiv_enforces_spacing_between_requests():
    clock = [100.0]
    slept = []

    async def fake_sleep(s):
        slept.append(s)
        clock[0] += s

    p = ArxivProvider(httpx2.AsyncClient(transport=httpx2.MockTransport(lambda r: httpx2.Response(200, text=ATOM))),
                      user_agent=UA, min_interval=3.0, clock=lambda: clock[0], sleep=fake_sleep)
    await p.search("a")
    assert slept == []
    clock[0] += 1.0
    await p.search("b")
    assert slept == [pytest.approx(2.0)]
    await asyncio.gather(p.search("c"), p.search("d"))  # lock serialises concurrent callers
    assert len(slept) == 3 and all(s == pytest.approx(3.0) for s in slept[1:])


# ---------------------------------------------------------------- DirectFetcher

HTML = ("<html><head><title>Page T</title></head><body><nav><a href='/rel'>r</a></nav>"
        "<article><p>" + "Readable sentence about retrieval. " * 20 + "</p></article>"
        "<a href='https://other.example.org/x#frag'>o</a><a href='mailto:a@b.c'>m</a></body></html>")


def public_resolver(mapping=None):
    mapping = mapping or {}

    async def resolve(host):
        return mapping.get(host, ["93.184.216.34"])

    return resolve


def html_handler(req: httpx2.Request):
    if req.url.path == "/robots.txt":
        return httpx2.Response(404)
    return httpx2.Response(200, headers={"content-type": "text/html; charset=utf-8"}, text=HTML)


async def test_direct_fetch_extracts_text_and_links():
    d = DirectFetcher(client_for(html_handler), user_agent=UA, resolver=public_resolver())
    page = await d.fetch("https://site.example.org/a")
    assert "Readable sentence" in page.text and page.provider == "direct"
    assert "https://site.example.org/rel" in page.links and "https://other.example.org/x" in page.links
    assert all(link.startswith("http") for link in page.links)


@pytest.mark.parametrize("addr", ["127.0.0.1", "10.0.0.5", "192.168.1.1", "169.254.169.254", "::1", "0.0.0.0",
                                  "224.0.0.1", "::ffff:127.0.0.1"])
async def test_direct_refuses_non_public_resolution(addr):
    called = []
    d = DirectFetcher(client_for(lambda r: called.append(r) or httpx2.Response(200)), user_agent=UA,
                      resolver=public_resolver({"evil.example.org": [addr]}))
    with pytest.raises(WebError, match="non-public"):
        await d.fetch("https://evil.example.org/")
    assert not called


async def test_direct_refuses_redirect_to_private_address_and_bad_scheme():
    reqs = []

    def handler(req):
        reqs.append(str(req.url))
        if req.url.path == "/robots.txt":
            return httpx2.Response(404)
        if req.url.host == "start.example.org":
            return httpx2.Response(302, headers={"location": "http://internal.example.org/secret"})
        return httpx2.Response(200, headers={"content-type": "text/html"}, text=HTML)

    d = DirectFetcher(client_for(handler), user_agent=UA,
                      resolver=public_resolver({"internal.example.org": ["10.1.2.3"]}))
    with pytest.raises(WebError, match="non-public"):
        await d.fetch("https://start.example.org/")
    assert not any("internal" in u for u in reqs)

    with pytest.raises(WebError, match="http"):
        await d.fetch("file:///etc/passwd")
    with pytest.raises(WebError, match="http"):
        await d.fetch("ftp://site.example.org/x")


async def test_direct_limits_redirect_hops():
    def handler(req):
        if req.url.path == "/robots.txt":
            return httpx2.Response(404)
        return httpx2.Response(302, headers={"location": "/next"})

    d = DirectFetcher(client_for(handler), user_agent=UA, resolver=public_resolver())
    with pytest.raises(WebError, match="redirect"):
        await d.fetch("https://site.example.org/")


async def test_direct_caps_size_and_rejects_content_types():
    def big(req):
        if req.url.path == "/robots.txt":
            return httpx2.Response(404)
        return httpx2.Response(200, headers={"content-type": "text/plain"}, content=b"word " * 1_000_000)

    d = DirectFetcher(client_for(big), user_agent=UA, resolver=public_resolver())
    page = await d.fetch("https://site.example.org/big", max_chars=10_000_000)
    assert len(page.text) <= 2 * 1024 * 1024

    def pdf(req):
        if req.url.path == "/robots.txt":
            return httpx2.Response(404)
        return httpx2.Response(200, headers={"content-type": "application/pdf"}, content=b"%PDF")

    d = DirectFetcher(client_for(pdf), user_agent=UA, resolver=public_resolver())
    with pytest.raises(WebError, match="content type"):
        await d.fetch("https://site.example.org/x.pdf")


async def test_direct_honours_robots_and_sends_user_agent():
    seen = []

    def handler(req):
        seen.append(req)
        if req.url.path == "/robots.txt":
            return httpx2.Response(200, text="User-agent: *\nDisallow: /private\n")
        return httpx2.Response(200, headers={"content-type": "text/html"}, text=HTML)

    d = DirectFetcher(client_for(handler), user_agent=UA, resolver=public_resolver())
    with pytest.raises(WebError, match="robots"):
        await d.fetch("https://site.example.org/private/page")
    assert (await d.fetch("https://site.example.org/public")).text
    assert all(r.headers["User-Agent"] == UA for r in seen)
    assert sum(r.url.path == "/robots.txt" for r in seen) == 1  # cached per host


# ---------------------------------------------------------------- Chain

class Stub:
    def __init__(self, name, *, search=None, fetch=None, error: WebError | None = None):
        self.name, self._s, self._f, self._e = name, search or [], fetch, error
        self.calls: list[str] = []

    async def search(self, query, *, max_results=5):
        self.calls.append("search")
        if self._e:
            raise self._e
        return self._s

    async def fetch(self, url, *, max_chars=12000):
        self.calls.append("fetch")
        if self._e:
            raise self._e
        return self._f


def sr(url, provider, title="t"):
    from habitat.contracts.web import SearchResult
    return SearchResult(title=title, url=url, provider=provider)


def pg(provider, text="body"):
    from habitat.contracts.web import Page
    return Page(url="https://x.example.org/", text=text, provider=provider)


async def test_chain_search_primary_success_skips_fallbacks():
    k, w, a = Stub("keenable", search=[sr("https://a/", "keenable")]), Stub("wikipedia"), Stub("arxiv")
    out = await ChainProvider(k, w, a, Stub("direct")).search("q")
    assert [r.provider for r in out] == ["keenable"] and not w.calls and not a.calls


async def test_chain_search_falls_back_merges_and_dedupes():
    k = Stub("keenable", error=WebError("402", retryable=False, status=402))
    w = Stub("wikipedia", search=[sr("https://same/", "wikipedia"), sr("https://w/", "wikipedia")])
    a = Stub("arxiv", search=[sr("https://same/", "arxiv"), sr("https://p/", "arxiv")])
    out = await ChainProvider(k, w, a, Stub("direct")).search("q")
    assert [(r.url, r.provider) for r in out] == [("https://same/", "wikipedia"), ("https://w/", "wikipedia"),
                                                  ("https://p/", "arxiv")]


async def test_chain_search_survives_one_fallback_failing_and_summarises_total_failure():
    err = WebError("down")
    out = await ChainProvider(Stub("keenable", error=err), Stub("wikipedia", error=err),
                              Stub("arxiv", search=[sr("https://p/", "arxiv")]), Stub("direct")).search("q")
    assert [r.provider for r in out] == ["arxiv"]
    with pytest.raises(WebError) as ei:
        await ChainProvider(Stub("keenable", error=WebError("e1")), Stub("wikipedia", error=WebError("e2")),
                            Stub("arxiv", error=WebError("e3")), Stub("direct")).search("q")
    msg = str(ei.value)
    assert "keenable: e1" in msg and "wikipedia: e2" in msg and "arxiv: e3" in msg


async def test_chain_fetch_routing_and_fallback_and_bounding():
    k, w, a, d = Stub("keenable", fetch=pg("keenable")), Stub("wikipedia", fetch=pg("wikipedia")), \
        Stub("arxiv", fetch=pg("arxiv")), Stub("direct", fetch=pg("direct"))
    chain = ChainProvider(k, w, a, d)
    assert (await chain.fetch("https://en.wikipedia.org/wiki/X")).provider == "wikipedia"
    assert (await chain.fetch("https://arxiv.org/abs/2401.1")).provider == "arxiv"
    assert (await chain.fetch("https://site.example.org/")).provider == "keenable"
    assert not d.calls

    k2 = Stub("keenable", error=WebError("x"))
    d2 = Stub("direct", fetch=pg("direct", text="y" * 100))
    page = await ChainProvider(k2, w, a, d2).fetch("https://site.example.org/", max_chars=10)
    assert page.provider == "direct" and len(page.text) == 10 and page.truncated

    with pytest.raises(WebError):
        await ChainProvider(k2, w, a, Stub("direct", error=WebError("y"))).fetch("https://site.example.org/")


async def test_chain_keenable_402_falls_back_end_to_end():
    def handler(req: httpx2.Request):
        if req.url.host == "api.keenable.ai":
            return httpx2.Response(402, json={"error": "insufficient_credits"})
        return httpx2.Response(200, json={"query": {"search": [{"title": "Wiki Page", "snippet": "<b>s</b>"}]}}) \
            if req.url.host == "en.wikipedia.org" else httpx2.Response(200, text=ATOM)

    chain = create_web_provider(Settings(web_provider="auto", keenable_api_key=KEY, user_agent=UA),
                                http_client=client_for(handler))
    out = await chain.search("q")
    assert {r.provider for r in out} == {"wikipedia", "arxiv"}
    assert chain.name == "chain" and isinstance(chain, WebProvider)


# ---------------------------------------------------------------- Fixture & factory

async def test_fixture_search_deterministic_and_labelled():
    p = FixtureProvider()
    a = await p.search("bm25 sparse retrieval")
    b = await p.search("bm25 sparse retrieval")
    assert a == b and a[0].url == "https://notes.example.org/bm25-basics"
    assert all(r.provider == "fixture" for r in a)
    assert await p.search("zzzzqqq") == []
    assert len(await p.search("retrieval", max_results=2)) == 2


async def test_fixture_corpus_shape_and_fetch():
    p = FixtureProvider()
    assert len(p._pages) == 10
    for url, raw in p._pages.items():
        assert raw["text"].startswith("SYNTHETIC FIXTURE")
        assert ".example." in url and 120 <= len(raw["text"].split()) <= 450, url
        page = await p.fetch(url) if not raw.get("delay_ms") else None
        if page:
            assert page.provider == "fixture" and page.links
    page = await p.fetch("https://notes.example.org/bm25-basics", max_chars=100)
    assert len(page.text) == 100 and page.truncated
    with pytest.raises(WebError) as ei:
        await p.fetch("https://nowhere.example.org/")
    assert not ei.value.retryable
    for raw in p._pages.values():  # cross-links resolve inside the corpus
        assert all(link in p._pages for link in raw["links"])


async def test_fixture_slow_page_is_cancellable():
    p = FixtureProvider()
    slow = next(u for u, r in p._pages.items() if r.get("delay_ms") == 8000)
    task = asyncio.ensure_future(p.fetch(slow))
    await asyncio.sleep(0.05)
    assert not task.done()
    start = time.monotonic()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert time.monotonic() - start < 1.0


def test_factory_modes():
    assert isinstance(create_web_provider(Settings(web_provider="fixture")), FixtureProvider)
    with pytest.raises(ValueError):
        create_web_provider(Settings(web_provider="bogus"))
    assert create_web_provider(Settings(web_provider="auto"),
                               http_client=client_for(lambda r: httpx2.Response(200))).name == "chain"
