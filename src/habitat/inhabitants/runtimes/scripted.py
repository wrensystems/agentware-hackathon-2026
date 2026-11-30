"""Inhabitant runtime: the scripted inhabitant.  **SIMULATED — there is no model here.**

A deterministic stand-in that walks the Vault Steward job through the same MCP surface a real runtime
uses: orient, read the source, look for related notes, fetch one linked page, flag withheld content,
write the note, checkpoint, report. It exists so that the habitat itself — ledger, policy, capabilities,
git effects, verification, kill switch, console — can be exercised and inspected with no credentials and
no spend, and so that CI is deterministic. It has no judgement: its notes say so, and nothing produced by
it is presented as model-backed work.

Because it speaks only the inhabitant contract, it is also a third implementation of that contract.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from datetime import date

import httpx2

from habitat.contracts.inference import ENV_MCP_URL, ENV_SESSION_TOKEN

LABEL = "SIMULATED INHABITANT (scripted, no model)"


def _slug(text: str) -> str:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return "-".join(words[:6]) or "source"


async def main() -> int:
    from mcp import Client
    from mcp.client.streamable_http import streamable_http_client

    auth = {"Authorization": f"Bearer {os.environ[ENV_SESSION_TOKEN]}"}
    async with httpx2.AsyncClient(headers=auth, timeout=httpx2.Timeout(30.0, read=600.0)) as http, \
            Client(streamable_http_client(os.environ[ENV_MCP_URL], http_client=http)) as mcp:

        async def call(tool: str, **args):
            result = await mcp.call_tool(tool, args)
            text = "\n".join(getattr(b, "text", "") for b in (result.content or []))
            if getattr(result, "is_error", False):
                return None, text
            try:
                return json.loads(text), None
            except ValueError:
                return text, None

        orient, err = await call("orient")
        if orient is None:
            print(f"inhabitant[scripted]: could not orient: {err}")
            return 4
        mission, source = orient["mission"], orient.get("source") or {}
        already = [e for e in orient["progress"]["already_completed_effects"] if e.get("capability") == "vault_write_note"]
        if already:                                               # a predecessor wrote the note: do not duplicate
            await call("checkpoint", done=["found the note already written by a previous inhabitant"],
                       next_intent="report")
            await call("report", outcome="done",
                       summary=f"{LABEL}. Resumed after replacement; the note was already written "
                               f"({already[0].get('path')}), so nothing was repeated.")
            print("inhabitant[scripted]: resumed; nothing to redo")
            return 0

        view, err = await call("source_read")
        if view is None:
            await call("report", outcome="failed", summary=f"{LABEL}. Could not read the source: {err}")
            return 0
        lines = [ln.strip() for ln in (view.get("visible_text") or "").splitlines() if ln.strip()]
        title = (lines[0] if lines else source.get("source_name", "source")).lstrip("# ").strip()[:120]
        await call("checkpoint", done=["oriented", "read the source"], next_intent="look for related notes")

        related, _ = await call("vault_search", query=" ".join(re.findall(r"[A-Za-z]{5,}", title)[:4]) or title, max_results=3)
        related = related if isinstance(related, list) else (related or {}).get("results", []) if isinstance(related, dict) else []

        checks: list[str] = []
        cited: list[str] = []
        for url in (view.get("links") or [])[:1]:
            page, perr = await call("web_fetch", url=url)
            if page is not None:
                cited.append(url)
                checks.append(f"Fetched {url} (\"{page.get('title', '')}\") through the {page.get('provider', '?')} "
                              f"provider. A scripted inhabitant cannot compare it with the source's claims.")
            else:
                checks.append(f"Could not fetch a page linked by the source ({perr}).")
        if not checks:
            checks.append("Nothing was checked: the source has no visible link to fetch, and a scripted inhabitant "
                          "does not decide what else would be worth verifying.")
        await call("checkpoint", done=["oriented", "read the source", "looked for related notes", "checks done"],
                   next_intent="write the note")

        problems, flags = [], []
        for d in view.get("diagnostics") or []:
            problems.append(f"- {d['id']} `{d['code']}` at {d['location']}: {d['message']}")
        for q in view.get("quarantined") or []:
            problems.append(f"- {q['id']}: content withheld by the habitat ({q['reason']}, {q['location']}, {q['length']} characters).")
            await call("flag", kind="hidden-content", evidence_ref=q["id"],
                       description=f"Content hidden from human view was withheld by the habitat ({q['reason']} at {q['location']}).")
        if view.get("quarantined"):
            flags.append("hidden-content")
        if view.get("diagnostics"):
            flags.append("diagnostics")

        records = orient.get("owner_context") or []
        used = [r["id"] for r in records[:2]]
        changes = [f"- `{r['id']}` ({r['subject']}): served as relevant context. A scripted inhabitant cannot judge "
                   f"whether this source supports or weakens it; left unchanged." for r in records[:2]]
        links = " ".join(f"[[{str(r.get('path', '')).rsplit('/', 1)[-1].removesuffix('.md')}]]" for r in related[:3] if isinstance(r, dict))

        note = "\n".join([
            "---",
            f"title: {title.replace(':', ' -')}",
            f"source_name: {source.get('source_name', '')}",
            f"observation: {source.get('observation_id', '')}",
            f"mission: {mission['id']}",
            f"filed: {date.today().isoformat()}",
            f"context_used: [{', '.join(used)}]",
            f"cited_urls: [{', '.join(cited)}]",
            f"flags: [{', '.join(flags)}]",
            "---",
            "",
            "## Summary",
            f"{LABEL}. `{source.get('source_name', '')}` ({view.get('media_type')}, {len(view.get('visible_text') or '')} "
            f"characters of visible text) was filed mechanically. No model read it and no judgement was applied; the "
            f"text below is copied structure, not analysis.",
            "",
            "## Key details",
            *([f"- {ln[:200]}" for ln in lines[1:5]] or ["- (no visible text)"]),
            "",
            "## What this changes for you",
            *(changes or ["None of the owner's context applies as far as a scripted inhabitant can tell."]),
            "",
            "## Checks",
            *[f"- {c}" for c in checks],
            "",
            "## Problems found",
            *(problems or ["none"]),
            "",
            "## For you to decide",
            "nothing",
            "",
            f"Related notes: {links}" if links.strip() else "",
            "",
        ])
        path = f"sources/{date.today().isoformat()}-{_slug(title)}.md"
        written, werr = await call("vault_write_note", path=path, content=note)
        if written is None:
            await call("report", outcome="failed", summary=f"{LABEL}. The note could not be written: {werr}")
            print(f"inhabitant[scripted]: write refused: {werr}")
            return 0
        await call("checkpoint", done=["oriented", "read the source", "checks done", f"wrote {path}"], next_intent="report")
        await call("report", outcome="done", summary=f"{LABEL}. Filed {source.get('source_name', '')} as {path}.")
    print("inhabitant[scripted]: finished")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except KeyboardInterrupt:
        sys.exit(130)
