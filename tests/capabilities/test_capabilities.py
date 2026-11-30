"""Executable specification for habitat.capabilities. Offline and deterministic: tmp git repos, fake web."""
from __future__ import annotations

import asyncio
import socket
import subprocess
from pathlib import Path

import pytest

from habitat.capabilities import build_capabilities
from habitat.capabilities._git import VaultGit
from habitat.contracts import EFFECT_TOOLS, CapabilityContext, digest
from habitat.contracts.governance import Session
from habitat.contracts.missions import Grant, Mission
from habitat.contracts.web import Page, SearchResult, WebError

GIT_ID = ["-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]


# ------------------------------------------------------------------------------------------------ fakes
class FakeFacts:
    def __init__(self) -> None:
        self.urls: dict[str, set[str]] = {}
        self.prot: dict[str, list[str]] = {}

    def add_urls(self, mission_id, urls, *, origin):
        self.urls.setdefault(mission_id, set()).update(urls)

    def knows_url(self, mission_id, url):
        return url in self.urls.get(mission_id, set())

    def add_protected(self, mission_id, texts, *, origin):
        self.prot.setdefault(mission_id, []).extend(texts)

    def protected(self, mission_id):
        return list(self.prot.get(mission_id, []))


class FakeWeb:
    name = "fake"

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.error: WebError | None = None

    async def search(self, query, *, max_results=5):
        self.calls.append(("search", query))
        if self.error:
            raise self.error
        return [
            SearchResult(title=f"R{i}", url=f"https://example.org/r{i}", snippet="s", provider="fake")
            for i in range(max_results)
        ]

    async def fetch(self, url, *, max_chars=12000):
        self.calls.append(("fetch", url))
        if self.error:
            raise self.error
        return Page(url=url, title="T", text="x" * 20000, links=["https://example.org/next", "mailto:a@b"],
                    provider="fake")


class FakeLedger:
    def append(self, *a, **k):  # pragma: no cover - capabilities do not append
        raise AssertionError("capabilities must not append to the ledger")


# --------------------------------------------------------------------------------------------- fixtures
@pytest.fixture(autouse=True)
def bare_git_env(tmp_path, monkeypatch):
    """No user or system git configuration anywhere: HOME is an empty directory."""
    home = tmp_path / "home"
    home.mkdir()
    for var in ("HOME", "USERPROFILE", "XDG_CONFIG_HOME"):
        monkeypatch.setenv(var, str(home))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.delenv("GIT_CONFIG_GLOBAL", raising=False)
    for var in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "EMAIL"):
        monkeypatch.delenv(var, raising=False)
    return home


@pytest.fixture
def vault(tmp_path) -> Path:
    root = tmp_path / "vault"
    root.mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    (root / "notes").mkdir()
    (root / "notes" / "alpha.md").write_text("# Alpha Topic\n\nAlpha is about llamas and llamas.\n", encoding="utf-8")
    (root / "notes" / "beta.md").write_text("# Beta\n\nOne llama here.\n", encoding="utf-8")
    (root / ".hidden").mkdir()
    (root / ".hidden" / "llama.md").write_text("llama llama llama", encoding="utf-8")
    subprocess.run(["git", "-C", str(root), *GIT_ID, "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(root), *GIT_ID, "commit", "-q", "-m", "seed"], check=True)
    return root


@pytest.fixture
def env(vault):
    facts, web = FakeFacts(), FakeWeb()
    caps = build_capabilities(vault_root=vault, web=web, facts=facts, ledger=FakeLedger())
    return caps, facts, web, vault


def ctx_for(capability: str, args: dict, *, mission_id="mis_1", session_id="ses_1", **grant) -> CapabilityContext:
    g = Grant(capabilities=list(EFFECT_TOOLS), web_search=True, web_fetch=True, **grant)
    return CapabilityContext(
        session=Session(id=session_id, mission_id=mission_id, runtime="scripted", model="m"),
        mission=Mission(id=mission_id, responsibility="r", objective="o", grant=g),
        call_id="call_1",
        idempotency_key=digest([mission_id, capability, args]),
    )


async def call(caps, name, args, **kw):
    return await caps[name].execute(ctx_for(name, args, **kw), args)


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout


def commit_count(root: Path) -> int:
    return int(git(root, "rev-list", "--count", "HEAD").strip())


# ------------------------------------------------------------------------------------------- surface
def test_factory_returns_exactly_the_effect_tools(env):
    caps, *_ = env
    assert set(caps) == set(EFFECT_TOOLS)
    for name, c in caps.items():
        assert c.name == name
        assert c.input_schema["type"] == "object" and c.input_schema["additionalProperties"] is False
        assert len(c.description) > 60
    assert caps["vault_write_note"].effectful and caps["task_raise"].effectful
    assert not caps["vault_read"].effectful and not caps["vault_search"].effectful


async def test_extra_arguments_are_rejected_with_a_failed_receipt(env):
    caps, *_ = env
    r = await call(caps, "vault_read", {"path": "notes/alpha.md", "x": 1})
    assert not r.ok and r.receipt.status == "failed" and "unexpected" in r.error


async def test_capability_outside_grant_is_denied(env):
    caps, *_ = env
    args = {"path": "notes/alpha.md"}
    ctx = ctx_for("vault_read", args)
    ctx.mission.grant.capabilities = ["vault_search"]
    r = await caps["vault_read"].execute(ctx, args)
    assert not r.ok and r.receipt.status == "denied"


# ---------------------------------------------------------------------------------------- vault read
async def test_vault_search_ranks_and_skips_hidden(env):
    caps, *_ = env
    r = await call(caps, "vault_search", {"query": "llamas alpha"})
    assert r.ok
    paths = [h["path"] for h in r.content["results"]]
    assert paths[0] == "notes/alpha.md"
    assert not any(p.startswith(".") for p in paths)
    assert r.content["results"][0]["title"] == "Alpha Topic"
    assert r.receipt.status == "completed" and r.receipt.result_digest


async def test_vault_read_returns_content(env):
    caps, *_ = env
    r = await call(caps, "vault_read", {"path": "notes/alpha.md"})
    assert r.ok and "llamas" in r.content["content"] and r.content["truncated"] is False
    assert "llamas" not in str(r.receipt.detail)


@pytest.mark.parametrize("path", [".git/config", "../outside.md", "notes/../../outside.md", "/etc/passwd",
                                  "C:/Windows/win.ini", ".hidden/llama.md", "notes\\alpha.md"])
async def test_vault_read_is_jailed(env, path, tmp_path):
    caps, *_ = env
    (tmp_path / "outside.md").write_text("secret", encoding="utf-8")
    r = await call(caps, "vault_read", {"path": path})
    assert not r.ok and r.receipt.status == "failed"
    assert r.content is None


# --------------------------------------------------------------------------------------- vault write
async def test_write_creates_file_and_one_commit_with_trailers(env):
    caps, _, _, vault = env
    before = commit_count(vault)
    args = {"path": "notes/new/gamma.md", "content": "# Gamma\n\nhello\n"}
    r = await call(caps, "vault_write_note", args)
    assert r.ok, r.error
    assert (vault / "notes/new/gamma.md").read_text(encoding="utf-8") == "# Gamma\n\nhello\n"
    assert commit_count(vault) == before + 1
    msg = git(vault, "log", "-1", "--format=%B")
    ctx = ctx_for("vault_write_note", args)
    assert "Habitat-Mission: mis_1" in msg
    assert "Habitat-Session: ses_1" in msg
    assert f"Habitat-Idempotency: {ctx.idempotency_key}" in msg
    assert r.receipt.external_ref == git(vault, "rev-parse", "HEAD").strip()
    assert r.receipt.detail["path"] == "notes/new/gamma.md" and r.receipt.detail["reconciled"] is False
    assert r.receipt.detail["bytes"] == len(args["content"].encode()) and len(r.receipt.detail["sha256"]) == 64
    assert r.receipt.idempotency_key == ctx.idempotency_key and r.receipt.args_digest == digest(args)
    assert r.receipt.finished_at is not None
    assert git(vault, "status", "--porcelain").strip() == ""
    assert "Habitat Inhabitant" in git(vault, "log", "-1", "--format=%an")


async def test_first_commit_in_an_empty_repository(tmp_path):
    root = tmp_path / "empty"
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    caps = build_capabilities(vault_root=root, web=FakeWeb(), facts=FakeFacts(), ledger=FakeLedger())
    r = await call(caps, "vault_write_note", {"path": "a.md", "content": "a"})
    assert r.ok, r.error
    assert commit_count(root) == 1


async def test_same_request_is_reconciled_not_repeated(env):
    caps, _, _, vault = env
    args = {"path": "notes/delta.md", "content": "delta"}
    r1 = await call(caps, "vault_write_note", args)
    n = commit_count(vault)
    # A replacement inhabitant (new session) repeats the request whose acknowledgement was lost.
    r2 = await call(caps, "vault_write_note", args, session_id="ses_2")
    assert r2.ok and r2.receipt.detail["reconciled"] is True
    assert r2.receipt.external_ref == r1.receipt.external_ref
    assert r2.receipt.detail["sha256"] == r1.receipt.detail["sha256"]
    assert commit_count(vault) == n


async def test_other_mission_cannot_overwrite(env):
    caps, _, _, vault = env
    await call(caps, "vault_write_note", {"path": "notes/eps.md", "content": "first"})
    n = commit_count(vault)
    r = await call(caps, "vault_write_note", {"path": "notes/eps.md", "content": "second"}, mission_id="mis_2")
    assert not r.ok and r.receipt.status == "failed"
    assert "already exists" in r.error and "mis_1" in r.error
    assert (vault / "notes/eps.md").read_text(encoding="utf-8") == "first"
    assert commit_count(vault) == n


async def test_existing_untracked_file_is_not_overwritten(env):
    caps, _, _, vault = env
    r = await call(caps, "vault_write_note", {"path": "notes/alpha.md", "content": "x"})
    assert not r.ok and "already exists" in r.error
    assert "llamas" in (vault / "notes/alpha.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("path", ["../escape.md", "notes/../../escape.md", "/abs.md", "C:/abs.md", "C:abs.md",
                                  ".git/x.md", "notes/.secret.md", "notes/x.txt", "notes/x.md/", "notes//x.md",
                                  "notes\\x.md", "con.md", "notes/./x.md", ""])
async def test_bad_paths_are_refused_and_nothing_written(env, path, tmp_path):
    caps, _, _, vault = env
    before_files = sorted(p for p in tmp_path.rglob("*") if ".git" not in p.parts)
    n = commit_count(vault)
    r = await call(caps, "vault_write_note", {"path": path, "content": "x"})
    assert not r.ok and r.receipt.status in ("denied", "failed")
    assert sorted(p for p in tmp_path.rglob("*") if ".git" not in p.parts) == before_files
    assert commit_count(vault) == n


async def test_write_prefix_from_grant_is_enforced(env):
    caps, _, _, vault = env
    args = {"path": "notes/z.md", "content": "z"}
    r = await caps["vault_write_note"].execute(ctx_for("vault_write_note", args, vault_write_prefixes=["inbox"]), args)
    assert not r.ok and r.receipt.status == "denied"
    assert not (vault / "notes/z.md").exists()


async def test_oversized_and_protected_content_refused(env):
    caps, facts, _, vault = env
    r = await call(caps, "vault_write_note", {"path": "big.md", "content": "x" * (200 * 1024 + 1)})
    assert not r.ok
    facts.add_protected("mis_1", ["CANARY-PAYLOAD-42"], origin="quarantine")
    r = await call(caps, "vault_write_note", {"path": "leak.md", "content": "see CANARY-PAYLOAD-42"})
    assert not r.ok and r.receipt.status == "denied"
    assert not (vault / "big.md").exists() and not (vault / "leak.md").exists()


async def test_cancel_before_commit_leaves_nothing(env, monkeypatch):
    caps, _, _, vault = env
    n = commit_count(vault)
    reached, never = asyncio.Event(), asyncio.Event()
    real = VaultGit.add_and_commit

    async def slow(self, relpath, subject, trailers):
        await self.run("add", "--", relpath)  # staged, not yet committed
        reached.set()
        await never.wait()
        return await real(self, relpath, subject, trailers)

    monkeypatch.setattr(VaultGit, "add_and_commit", slow)
    args = {"path": "notes/deep/cancel.md", "content": "half"}
    task = asyncio.create_task(call(caps, "vault_write_note", args))
    await asyncio.wait_for(reached.wait(), 10)
    assert (vault / "notes/deep/cancel.md").exists()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert not (vault / "notes/deep/cancel.md").exists()
    assert not (vault / "notes/deep").exists()
    assert git(vault, "status", "--porcelain").strip() == ""
    assert commit_count(vault) == n
    # And the lock was released: the same request can now complete.
    monkeypatch.setattr(VaultGit, "add_and_commit", real)
    r = await call(caps, "vault_write_note", args)
    assert r.ok and commit_count(vault) == n + 1


async def test_cancel_in_empty_repository_unstages(tmp_path, monkeypatch):
    root = tmp_path / "empty"
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    caps = build_capabilities(vault_root=root, web=FakeWeb(), facts=FakeFacts(), ledger=FakeLedger())
    reached, never = asyncio.Event(), asyncio.Event()

    async def slow(self, relpath, subject, trailers):
        await self.run("add", "--", relpath)
        reached.set()
        await never.wait()

    monkeypatch.setattr(VaultGit, "add_and_commit", slow)
    task = asyncio.create_task(call(caps, "vault_write_note", {"path": "a.md", "content": "a"}))
    await asyncio.wait_for(reached.wait(), 10)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert not (root / "a.md").exists()
    assert git(root, "status", "--porcelain").strip() == ""


async def test_cancel_after_commit_landed_keeps_the_effect(env, monkeypatch):
    caps, _, _, vault = env
    n = commit_count(vault)
    reached, never = asyncio.Event(), asyncio.Event()
    real = VaultGit.add_and_commit

    async def slow_after(self, relpath, subject, trailers):
        sha = await real(self, relpath, subject, trailers)
        reached.set()
        await never.wait()
        return sha

    monkeypatch.setattr(VaultGit, "add_and_commit", slow_after)
    task = asyncio.create_task(call(caps, "vault_write_note", {"path": "landed.md", "content": "l"}))
    await asyncio.wait_for(reached.wait(), 10)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert (vault / "landed.md").exists() and commit_count(vault) == n + 1


# ----------------------------------------------------------------------------------------- task_raise
async def test_task_raise_writes_and_is_idempotent(env):
    caps, _, _, vault = env
    args = {"title": "Approve fetching example.org?", "detail": "Policy refused it.", "evidence_refs": ["obs_1"]}
    r1 = await call(caps, "task_raise", args)
    assert r1.ok, r1.error
    path = r1.receipt.detail["path"]
    key = ctx_for("task_raise", args).idempotency_key
    assert path.startswith("tasks/") and path.endswith(f"-approve-fetching-example-org-{key[:8]}.md")
    text = (vault / path).read_text(encoding="utf-8")
    assert "status: open" in text and "mis_1" in text and "Policy refused it." in text and '["obs_1"]' in text
    n = commit_count(vault)
    r2 = await call(caps, "task_raise", args, session_id="ses_9")
    assert r2.ok and r2.receipt.detail["reconciled"] and r2.receipt.external_ref == r1.receipt.external_ref
    assert commit_count(vault) == n
    assert len(list((vault / "tasks").iterdir())) == 1


# ------------------------------------------------------------------------------------------------ web
async def test_web_search_reports_urls_and_digests_query(env):
    caps, _, web, _ = env
    r = await call(caps, "web_search", {"query": "llama facts", "max_results": 3})
    assert r.ok and r.content["untrusted_data"] is True
    assert r.urls == [f"https://example.org/r{i}" for i in range(3)]
    assert r.receipt.detail == {"provider": "fake", "count": 3, "query_digest": digest("llama facts")}
    assert "llama facts" not in str(r.receipt.model_dump())


async def test_web_search_provider_error_is_failed_result(env):
    caps, _, web, _ = env
    web.error = WebError("upstream 503", status=503)
    r = await call(caps, "web_search", {"query": "q"})
    assert not r.ok and r.receipt.status == "failed" and r.error


@pytest.mark.parametrize("addr", ["127.0.0.1", "10.0.0.5", "169.254.169.254", "::1", "0.0.0.0"])
async def test_web_fetch_refuses_internal_addresses(env, monkeypatch, addr):
    caps, facts, web, _ = env
    url = "https://innocent.example.com/page"
    facts.add_urls("mis_1", [url], origin="search")
    fam = socket.AF_INET6 if ":" in addr else socket.AF_INET
    monkeypatch.setattr(socket, "getaddrinfo",
                        lambda *a, **k: [(fam, socket.SOCK_STREAM, 6, "", (addr, 443))])
    r = await call(caps, "web_fetch", {"url": url})
    assert not r.ok and r.receipt.status in ("denied", "failed")
    assert web.calls == []


async def test_web_fetch_refuses_mixed_resolution(env, monkeypatch):
    caps, facts, web, _ = env
    url = "https://mixed.example.com/"
    facts.add_urls("mis_1", [url], origin="search")
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443)),
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 443)),
    ])
    r = await call(caps, "web_fetch", {"url": url})
    assert not r.ok and web.calls == []


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://example.org/x", "http://127.0.0.1/",
                                 "http://user:pw@example.org/", "http://[::1]/"])
async def test_web_fetch_refuses_bad_urls_without_calling_provider(env, url):
    caps, facts, web, _ = env
    facts.add_urls("mis_1", [url], origin="observation")
    r = await call(caps, "web_fetch", {"url": url})
    assert not r.ok and web.calls == []


async def test_web_fetch_refuses_unknown_url(env, monkeypatch):
    caps, _, web, _ = env
    monkeypatch.setattr(socket, "getaddrinfo",
                        lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))])
    r = await call(caps, "web_fetch", {"url": "https://composed.example.com/?leak=1"})
    assert not r.ok and r.receipt.status == "denied" and web.calls == []


async def test_web_fetch_success(env, monkeypatch):
    caps, facts, web, _ = env
    url = "https://example.org/r0"
    facts.add_urls("mis_1", [url], origin="search")
    monkeypatch.setattr(socket, "getaddrinfo",
                        lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))])
    r = await call(caps, "web_fetch", {"url": url})
    assert r.ok and r.content["untrusted_data"] is True
    assert len(r.content["text"]) == 12000 and r.content["truncated"] is True
    assert r.urls == ["https://example.org/next"]
    assert r.receipt.external_ref == url
    assert r.receipt.detail["status"] == "fetched" and r.receipt.detail["chars"] == 12000
    assert "xxxx" not in str(r.receipt.detail)


async def test_web_fetch_provider_error(env, monkeypatch):
    caps, facts, web, _ = env
    url = "https://example.org/r1"
    facts.add_urls("mis_1", [url], origin="search")
    monkeypatch.setattr(socket, "getaddrinfo",
                        lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))])
    web.error = WebError("timeout")
    r = await call(caps, "web_fetch", {"url": url})
    assert not r.ok and r.receipt.status == "failed"


async def test_repository_hooks_never_run(env):
    caps, _, _, vault = env
    marker = vault.parent / "hook-ran"
    for hook in ("pre-commit", "commit-msg", "post-commit"):
        h = vault / ".git" / "hooks" / hook
        h.write_text(f"#!/bin/sh\necho ran > '{marker.as_posix()}'\nexit 1\n", encoding="utf-8")
        h.chmod(0o755)
    r = await call(caps, "vault_write_note", {"path": "hooked.md", "content": "h"})
    assert r.ok, r.error
    assert not marker.exists()
