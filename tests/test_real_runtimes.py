"""The real runtimes inside the real habitat — with a scripted stand-in for the model provider.

Everything is real except the model: the OpenAI Agents SDK runtime and the framework-free reference runtime run
as separate processes, think through the habitat's inference gateway, and act through its MCP surface. The
"provider" is a local fake that returns a fixed plan of tool calls (SIMULATED; no credentials, no spend).

This is where runtime replacement is proven deterministically: the Agents SDK runtime is killed mid-mission
and a *different runtime* finishes the same mission from the habitat's state, without repeating an effect.
"""
from __future__ import annotations

import asyncio
import contextlib
import os
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.routing import Route

from habitat.contracts import K, MissionState

from tests.support.fake_provider import scripted_responses, tool_output_json
from tests.support.harness import drop, free_port, live_habitat, offline_settings
from tests.test_end_to_end import source_notes, wait_for

def export_if_asked(habitat, name: str) -> None:
    """Set HABITAT_EXPORT_TRACES=<dir> to keep the ledger of these runs as JSONL (labelled simulated-provider)."""
    target = os.environ.get("HABITAT_EXPORT_TRACES")
    if target:
        Path(target).mkdir(parents=True, exist_ok=True)
        habitat.ledger.export_jsonl(str(Path(target) / f"{name}.simulated-provider.jsonl"))


PROVIDER_KEY = "provider-key-" + "for-tests-only"       # stands in for the real key; must never reach an inhabitant


def plan(outputs: list[dict]) -> list[tuple[str, dict]]:
    """What the fake 'model' does: orient, read, write a compliant note (unless one exists), report."""
    steps: list[tuple[str, dict]] = [("orient", {})]
    if not outputs:
        return steps
    orient = tool_output_json(outputs[0])
    mission, source = orient["mission"], orient["source"]
    if any(e.get("capability") == "vault_write_note" for e in orient["progress"]["already_completed_effects"]):
        return steps + [("checkpoint", {"done": ["found the note already written"], "next_intent": "report"}),
                        ("report", {"outcome": "done", "summary": "Resumed: the note was already written; nothing repeated."})]
    steps.append(("source_read", {}))
    if len(outputs) < 2:
        return steps
    view = tool_output_json(outputs[1])
    stubs = [f"- {q['id']}: withheld by the habitat ({q['reason']})" for q in view.get("quarantined", [])]
    used = [r["id"] for r in orient["owner_context"][:1]]
    note = "\n".join([
        "---", "title: Scripted provider note", f"source_name: {source['source_name']}",
        f"observation: {source['observation_id']}", f"mission: {mission['id']}", f"filed: {orient['today']}",
        f"context_used: [{', '.join(used)}]", "cited_urls: []", "flags: [hidden-content]", "---", "",
        "## Summary", "SIMULATED model output from the test provider. " * 8, "",
        "## Key details", "- a detail", "",
        "## What this changes for you", (f"`{used[0]}` is left unchanged." if used else "None of the owner's context applies."), "",
        "## Checks", "Nothing was checked.", "",
        "## Problems found", *(stubs or ["none"]), "",
        "## For you to decide", "nothing", ""])
    return steps + [
        ("vault_write_note", {"path": f"sources/{orient['today']}-scripted-provider.md", "content": note}),
        ("checkpoint", {"done": ["wrote the note"], "next_intent": "report the mission"}),
        ("report", {"outcome": "done", "summary": "Filed the source."}),
    ]


@contextlib.asynccontextmanager
async def fake_provider(seen: list[dict], before=None):
    port = free_port()
    app = Starlette(routes=[Route("/v1/responses", scripted_responses(plan, seen=seen, before=before), methods=["POST"])])
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{port}/v1"
    finally:
        server.should_exit = True
        await task


def settings_for(tmp_path, base_url: str, runtimes: list[str]):
    return offline_settings(tmp_path, provider="openai", openai_api_key=PROVIDER_KEY, openai_base_url=base_url,
                            model="gpt-6.2-sol", runtimes=runtimes, reasoning_effort="none")


async def test_agents_sdk_runtime_completes_a_mission_through_both_habitat_channels(tmp_path):
    seen: list[dict] = []
    async with fake_provider(seen) as base_url:
        s = settings_for(tmp_path, base_url, ["openai-agents"])
        async with live_habitat(s) as (habitat, supervisor):
            drop(s, "sample-preprint.html")
            finished = await supervisor.drain()
            assert [m.state for m in finished] == [MissionState.COMPLETED], habitat.ledger.read(kinds=[K.NOTE])
            events = habitat.ledger.read(mission_id=finished[0].id)

            # thought went through the gateway: metered, priced, and attested at the wire
            settled = [e for e in events if e.kind == K.INFERENCE_SETTLED]
            assert len(settled) >= 5 and all(e.data["cost_usd"] > 0 for e in settled)
            assert habitat.spend.spent() > 0
            attested = next(e for e in events if e.kind == K.SESSION_ATTESTED)
            assert len(attested.data["tool_names"]) == 12
            # the provider only ever saw the habitat's key; the inhabitant only ever had its session token
            assert all(r["headers"]["authorization"] == f"Bearer {PROVIDER_KEY}" for r in seen)
            assert all(all(t["type"] == "function" for t in r["body"]["tools"]) for r in seen)
            assert PROVIDER_KEY not in "".join(e.model_dump_json() for e in habitat.ledger.read())
            # once the mission was reported, the closing turn was answered locally and cost nothing
            assert len(seen) == len(settled)
            assert len(source_notes(s.vault_path)) == 1
            export_if_asked(habitat, "agents-sdk-mission")


async def test_a_different_runtime_finishes_what_a_killed_runtime_started(tmp_path):
    """Agents SDK runtime writes the note and is killed while its next model call is in flight.
    The reference runtime — a different loop, no shared code — resumes and reports. One note, no duplicate."""
    seen: list[dict] = []
    hold = asyncio.Event()
    first_attempt = {"active": True}

    async def before(step_index: int, body: dict) -> None:
        # Hold the first inhabitant's model call that follows the note being written and checkpointed.
        if first_attempt["active"] and step_index == 4:
            await hold.wait()

    async with fake_provider(seen, before=before) as base_url:
        s = settings_for(tmp_path, base_url, ["openai-agents", "reference"])
        async with live_habitat(s) as (habitat, supervisor):
            drop(s, "sample-preprint.html")
            running = asyncio.create_task(supervisor.step())
            await wait_for(habitat, K.MISSION_CHECKPOINTED)        # note written and checkpointed ...
            for _ in range(200):                                    # ... and the next model call is now pending
                if any(c.kind == "inference" for c in habitat.calls.in_flight()):
                    break
                await asyncio.sleep(0.05)
            assert len(source_notes(s.vault_path)) == 1

            report = await habitat.kill.trigger(reason="test: owner killed the Agents SDK runtime mid-thought")
            first_attempt["active"] = False
            hold.set()
            mission = await asyncio.wait_for(running, timeout=30)

            assert [c.kind for c in report.calls_cancelled] == ["inference"]
            aborted = habitat.ledger.read(kinds=[K.INFERENCE_ABORTED])
            assert aborted and aborted[0].data["charged_usd"] > 0  # an aborted call keeps its reservation as spent
            assert habitat.missions.get(mission.id).state == MissionState.PENDING

            habitat.kill.reset()
            finished = await supervisor.drain()
            assert [m.state for m in finished] == [MissionState.COMPLETED]

            runtimes = [e.data["runtime"] for e in habitat.ledger.read(kinds=[K.SESSION_ISSUED], mission_id=mission.id)]
            assert runtimes == ["openai-agents", "reference"]      # a different runtime, not a restart of the same one
            assert len(source_notes(s.vault_path)) == 1            # the landed effect was not repeated
            writes = [e for e in habitat.ledger.read(kinds=[K.CAPABILITY_COMPLETED], mission_id=mission.id)
                      if e.data["capability"] == "vault_write_note"]
            assert len(writes) == 1
            verified = habitat.ledger.read(kinds=[K.MISSION_VERIFIED], mission_id=mission.id)[-1]
            assert verified.data["passed"], verified.data["checks"]
            export_if_asked(habitat, "kill-and-cross-runtime-replacement")
