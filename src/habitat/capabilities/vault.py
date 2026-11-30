"""Vault capabilities: search, read, create-only note writing, and raising tasks for the owner."""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from habitat.contracts import CapabilityContext, CapabilityResult, utcnow
from habitat.contracts.capabilities import TASK_RAISE, VAULT_READ, VAULT_SEARCH, VAULT_WRITE_NOTE
from habitat.contracts.governance import MissionFacts

from ._base import BaseCapability
from ._git import GitError, NoteExists, VaultGit
from ._paths import PathRefused, jail

READ_MAX_CHARS = 20_000
WRITE_MAX_BYTES = 200 * 1024
SEARCH_MAX_FILE_BYTES = 1_000_000
_WORD = re.compile(r"[\w][\w\-']*", re.UNICODE)


# --------------------------------------------------------------------------------------------- search
def _title_of(text: str, fallback: str) -> str:
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        for line in lines[1:40]:
            if line.strip() == "---":
                break
            if line.lower().startswith("title:"):
                t = line.split(":", 1)[1].strip().strip("\"'")
                if t:
                    return t
    for line in lines[:200]:
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


def _search_sync(root: Path, query: str, limit: int) -> list[dict[str, Any]]:
    terms = [t.lower() for t in _WORD.findall(query)]
    if not terms:
        return []
    hits: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*.md")):
        rel = path.relative_to(root)
        if any(part.startswith(".") for part in rel.parts):
            continue
        try:
            if not path.is_file() or path.stat().st_size > SEARCH_MAX_FILE_BYTES:
                continue
            path.resolve().relative_to(root)  # never follow a symlink out of the vault
            text = path.read_text(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            continue
        title = _title_of(text, path.stem)
        body_l, title_l = text.lower(), title.lower()
        score = 0
        for t in terms:
            score += 3 * title_l.count(t) + body_l.count(t)
        if score <= 0:
            continue
        first = min((i for i in (body_l.find(t) for t in terms) if i >= 0), default=0)
        start = max(0, first - 80)
        snippet = " ".join(text[start:start + 240].split())
        hits.append({"path": rel.as_posix(), "title": title, "snippet": snippet, "score": score})
    hits.sort(key=lambda h: (-h["score"], h["path"]))
    return hits[:limit]


class VaultSearch(BaseCapability):
    name = VAULT_SEARCH
    effectful = False
    description = (
        "Keyword search over the Markdown notes (*.md) in the owner's vault. Use it before writing a note to "
        "find related or duplicate notes. Results are ranked by how often your words appear in each note's "
        "title (weighted) and body, and give path, title, a short snippet and a score; read a note in full with "
        "vault_read. Hidden files and directories are never searched."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "minLength": 1, "maxLength": 500, "description": "Keywords to look for."},
            "max_results": {"type": "integer", "minimum": 1, "maximum": 10, "description": "Default 5."},
        },
        "required": ["query"],
        "additionalProperties": False,
    }

    def __init__(self, facts: MissionFacts, vault_root: Path) -> None:
        super().__init__(facts)
        self._root = Path(vault_root).resolve()

    async def run(self, ctx: CapabilityContext, args: dict[str, Any], started: datetime) -> CapabilityResult:
        limit = args.get("max_results", 5)
        try:
            hits = await asyncio.to_thread(_search_sync, self._root, args["query"], limit)
        except OSError as e:
            return self.fail(ctx, args, started, f"Vault search failed: {e.__class__.__name__}.")
        content = {"query": args["query"], "results": hits}
        return self.ok(ctx, args, started, content, detail={"count": len(hits)})


# ----------------------------------------------------------------------------------------------- read
class VaultRead(BaseCapability):
    name = VAULT_READ
    effectful = False
    description = (
        "Read one file from the owner's vault by its vault-relative path (e.g. 'notes/topic.md', as returned by "
        "vault_search). Returns the text, cut to about 20,000 characters ('truncated' tells you if it was cut). "
        "Refused: absolute paths, '..', hidden files or directories (anything starting with '.', including "
        ".git), and anything outside the vault."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "minLength": 1, "maxLength": 512, "description": "Vault-relative path."},
        },
        "required": ["path"],
        "additionalProperties": False,
    }

    def __init__(self, facts: MissionFacts, vault_root: Path) -> None:
        super().__init__(facts)
        self._root = Path(vault_root).resolve()

    async def run(self, ctx: CapabilityContext, args: dict[str, Any], started: datetime) -> CapabilityResult:
        try:
            rel, target = jail(self._root, args["path"], require_md=False)
        except PathRefused as e:
            return self.fail(ctx, args, started, f"Refused: {e}.", detail={"rule": "vault.path"})
        if not target.is_file():
            return self.fail(ctx, args, started, f"No such file in the vault: {rel}.")
        try:
            with open(target, "rb") as fh:
                raw = fh.read(READ_MAX_CHARS * 4 + 4)
            size = target.stat().st_size
        except OSError as e:
            return self.fail(ctx, args, started, f"Could not read {rel}: {e.__class__.__name__}.")
        text = raw.decode("utf-8", errors="replace")
        truncated = len(text) > READ_MAX_CHARS or size > len(raw)
        text = text[:READ_MAX_CHARS]
        content = {"path": rel, "content": text, "truncated": truncated}
        return self.ok(ctx, args, started, content, detail={"path": rel, "bytes": size, "truncated": truncated})


# --------------------------------------------------------------------------------------- write + task
class _GitWriter(BaseCapability):
    effectful = True

    def __init__(self, facts: MissionFacts, vault_root: Path, git: VaultGit) -> None:
        super().__init__(facts)
        self._root = Path(vault_root).resolve()
        self.git = git

    async def _create(
        self, ctx: CapabilityContext, args: dict[str, Any], started: datetime, rel: str, target: Path, text: str,
        *, subject: str, extra_content: dict[str, Any] | None = None,
    ) -> CapabilityResult:
        data = text.encode("utf-8")
        if len(data) > WRITE_MAX_BYTES:
            return self.fail(ctx, args, started, f"Refused: content exceeds {WRITE_MAX_BYTES} bytes.")
        if self._contains_protected(ctx, text, rel):
            return self.fail(
                ctx, args, started,
                "Refused: the content contains text marked as protected for this mission (quarantined or "
                "credential-shaped material from the source). Do not copy it into the vault.",
                status="denied", detail={"rule": "protected.text"},
            )
        try:
            outcome = await self.git.create_file_and_commit(
                rel, target, data, subject=subject, mission_id=ctx.mission.id, session_id=ctx.session.id,
                idempotency_key=ctx.idempotency_key,
            )
        except NoteExists as e:
            who = f" (written by mission {e.written_by})" if e.written_by else ""
            return self.fail(
                ctx, args, started,
                f"Refused: {rel} already exists{who}. Notes are create-only; choose a new path.",
                detail={"path": rel, "rule": "vault.create_only"},
            )
        except (GitError, OSError) as e:
            return self.fail(ctx, args, started, f"Could not record the note in git: {e}"[:400], detail={"path": rel})
        if outcome.reconciled:
            # The effect already happened under this idempotency key; describe what is actually committed.
            _, out, _ = await self.git.run("show", "--name-only", "--format=", outcome.sha, check=False)
            committed = [p for p in out.splitlines() if p.strip()]
            rel = committed[0] if committed else rel
            _, blob, _ = await self.git.run("show", f"{outcome.sha}:{rel}", check=False)
            data = blob.encode("utf-8")
        detail = {
            "path": rel,
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "reconciled": outcome.reconciled,
        }
        content = {"path": rel, "commit": outcome.sha, "reconciled": outcome.reconciled, **(extra_content or {})}
        return self.ok(ctx, args, started, content, external_ref=outcome.sha, detail=detail)


class VaultWriteNote(_GitWriter):
    name = VAULT_WRITE_NOTE
    description = (
        "Create a NEW Markdown note in the owner's vault and commit it to the vault's git history. Create-only: "
        "it never overwrites, edits or deletes; if the path already exists you get an error and should pick a "
        "new path (use vault_search first). Repeating exactly the same request is safe: it returns the original "
        "commit instead of writing twice. Refused: paths that are absolute, contain '..', have hidden components "
        "(starting with '.'), do not end in .md, or fall outside the directories this mission may write to; "
        "content over 200 KB; content containing text the habitat has marked as protected."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string", "minLength": 1, "maxLength": 256,
                "description": "Vault-relative POSIX path ending in .md, e.g. 'notes/2026-11-topic.md'.",
            },
            "content": {"type": "string", "minLength": 1, "maxLength": WRITE_MAX_BYTES, "description": "Markdown."},
        },
        "required": ["path", "content"],
        "additionalProperties": False,
    }

    async def run(self, ctx: CapabilityContext, args: dict[str, Any], started: datetime) -> CapabilityResult:
        try:
            rel, target = jail(self._root, args["path"], require_md=True)
        except PathRefused as e:
            return self.fail(ctx, args, started, f"Refused: {e}.", status="denied", detail={"rule": "vault.path"})
        prefixes = [p.strip("/") for p in ctx.mission.grant.vault_write_prefixes if p.strip("/")]
        if prefixes and not any(rel == p or rel.startswith(p + "/") for p in prefixes):
            return self.fail(
                ctx, args, started,
                f"Refused: this mission may only write under: {', '.join(p + '/' for p in prefixes)}.",
                status="denied", detail={"rule": "vault.write_prefix"},
            )
        return await self._create(ctx, args, started, rel, target, args["content"], subject=f"habitat: add {rel}")


def _slug(title: str) -> str:
    words = re.findall(r"[a-z0-9]+", title.lower())
    slug = "-".join(words)[:40].strip("-")
    return slug or "task"


class TaskRaise(_GitWriter):
    name = TASK_RAISE
    description = (
        "Hand a decision to the human owner without waiting for them: writes an open task file under tasks/ in "
        "the vault (committed to git) with your title, the detail of what needs deciding and why, and optional "
        "evidence references (vault paths, URLs, observation ids). Use it when something needs the owner's "
        "judgement or approval, e.g. an action you were refused or an ambiguity you cannot resolve. Repeating "
        "the same request is safe and does not create a second task. Refused: text marked as protected."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "title": {"type": "string", "minLength": 1, "maxLength": 200, "description": "One-line summary."},
            "detail": {
                "type": "string", "minLength": 1, "maxLength": 20_000,
                "description": "What the owner needs to decide, and why.",
            },
            "evidence_refs": {
                "type": "array", "maxItems": 20, "items": {"type": "string", "maxLength": 500},
                "description": "Optional references supporting the task.",
            },
        },
        "required": ["title", "detail"],
        "additionalProperties": False,
    }

    async def run(self, ctx: CapabilityContext, args: dict[str, Any], started: datetime) -> CapabilityResult:
        now = utcnow()
        title = " ".join(args["title"].split())
        key8 = re.sub(r"[^A-Za-z0-9]", "", ctx.idempotency_key)[:8] or "task"
        rel = f"tasks/{now:%Y%m%d}-{_slug(title)}-{key8.lower()}.md"
        try:
            rel, target = jail(self._root, rel, require_md=True)
        except PathRefused as e:  # pragma: no cover - the path is ours
            return self.fail(ctx, args, started, f"Refused: {e}.")
        refs = [str(r) for r in args.get("evidence_refs", [])]
        text = (
            "---\n"
            f"title: {json.dumps(title, ensure_ascii=False)}\n"
            "raised_by:\n"
            f"  mission: {json.dumps(ctx.mission.id)}\n"
            f"  session: {json.dumps(ctx.session.id)}\n"
            f"created: {now.isoformat(timespec='seconds')}\n"
            f"evidence_refs: {json.dumps(refs, ensure_ascii=False)}\n"
            "status: open\n"
            "---\n\n"
            f"# {title}\n\n"
            f"{args['detail'].rstrip()}\n"
        )
        return await self._create(
            ctx, args, started, rel, target, text, subject=f"habitat: raise task {rel}",
            extra_content={"status": "open"},
        )
