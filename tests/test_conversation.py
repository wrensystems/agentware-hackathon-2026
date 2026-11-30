"""The habitat as something a person talks to and lives with — end to end, no credentials.

Real habitat throughout (SQLite, organs, MCP surface, gateway, supervisor, inhabitant processes). The "mind" is
either the scripted inhabitant or the real runtimes against the scripted stand-in provider.
"""
from __future__ import annotations

import asyncio
import contextlib

import uvicorn
from starlette.applications import Starlette
from starlette.routing import Route

from habitat.contracts import K, MissionState

from tests.support.fake_provider import scripted_responses, tool_output_json
from tests.support.harness import free_port, live_habitat, mcp_call, offline_settings


async def test_the_owner_speaks_and_an_inhabitant_answers_in_the_same_thread(tmp_path):
    s = offline_settings(tmp_path)
    async with live_habitat(s) as (habitat, supervisor):
        thread, message, mission = habitat.owner_says("How did I sleep this week, and what is on my calendar?")
        assert mission.responsibility == "companion" and mission.context["thread_id"] == thread.id
        finished = await supervisor.drain()
        assert [m.state for m in finished] == [MissionState.COMPLETED]

        messages = habitat.conversations.messages(thread.id)
        assert [m.role for m in messages] == ["owner", "inhabitant"]
        reply = messages[-1]
        assert reply.runtime == "scripted" and reply.session_id and "SIMULATED" in reply.text
        verified = habitat.ledger.read(mission_id=mission.id, kinds=[K.MISSION_VERIFIED])[-1]
        assert verified.data["passed"], verified.data["checks"]
        # it acted only through granted, governed tools - the same path as any other mission
        used = {e.data["capability"] for e in habitat.ledger.read(mission_id=mission.id, kinds=[K.CAPABILITY_STARTED])}
        assert {"orient", "calendar_list", "say", "report"} <= used


async def test_each_inhabitant_is_shown_only_the_tools_its_mission_grants(tmp_path):
    from mcp import Client
    from mcp.client.streamable_http import streamable_http_client
    import httpx2

    s = offline_settings(tmp_path)
    async with live_habitat(s) as (habitat, _):
        _, _, mission = habitat.owner_says("hello")
        session, token = habitat.sessions.issue(mission_id=mission.id, runtime="hand-driven", model="none")
        habitat.missions.claim(mission.id, session.id, lease_seconds=120)
        async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}) as http, \
                Client(streamable_http_client(f"{s.base_url}/mcp", http_client=http)) as mcp:
            names = {t.name for t in (await mcp.list_tools()).tools}
        assert names == set(mission.grant.capabilities)
        assert {"say", "calendar_list", "home_set"} <= names
        assert "vault_write_note" not in names                     # the companion was never granted it
        ok, text = await mcp_call(s, token, "vault_write_note", path="sources/x.md", content="# x\n")
        assert not ok and "grant.capability" in text


async def test_only_the_owner_can_widen_authority_and_then_the_habitat_acts(tmp_path):
    s = offline_settings(tmp_path)
    async with live_habitat(s) as (habitat, _):
        thread, _, mission = habitat.owner_says("Please cancel my call with Tomasz.")
        session, token = habitat.sessions.issue(mission_id=mission.id, runtime="hand-driven", model="none")
        habitat.missions.claim(mission.id, session.id, lease_seconds=120)
        events = habitat.organs["calendar"].state()["events"]
        owner_event = next(e for e in events if e["created_by"] == "owner" and not e["flexible"])

        ok, text = await mcp_call(s, token, "calendar_cancel", event_id=owner_event["id"], reason="the owner asked")
        assert not ok and "calendar.owner_event" in text and "approval" in text
        pending = habitat.approvals.list(state="pending")
        assert len(pending) == 1 and pending[0]["capability"] == "calendar_cancel"
        still = {e["id"]: e for e in habitat.organs["calendar"].state()["events"]}
        assert still[owner_event["id"]]["status"] == "confirmed"   # nothing happened yet

        # asking again does not multiply approvals, and nothing the inhabitant says can grant one
        ok, _ = await mcp_call(s, token, "calendar_cancel", event_id=owner_event["id"], reason="the owner asked")
        assert not ok and len(habitat.approvals.list(state="pending")) == 1

        decided = await habitat.decide_approval(pending[0]["id"], granted=True)   # the owner's act
        assert decided["state"] == "used" and "carried out" in decided["outcome"]
        after = {e["id"] for e in habitat.organs["calendar"].state()["events"]}
        assert owner_event["id"] not in after                      # cancelled events leave the confirmed view
        kinds = [e.kind for e in habitat.ledger.read(mission_id=mission.id)]
        assert K.APPROVAL_REQUESTED in kinds and K.APPROVAL_GRANTED in kinds and K.APPROVAL_USED in kinds
        said = habitat.conversations.messages(thread.id)[-1]
        assert said.role == "habitat" and "approved" in said.text


async def test_some_things_no_approval_unlocks(tmp_path):
    s = offline_settings(tmp_path)
    async with live_habitat(s) as (habitat, _):
        _, _, mission = habitat.owner_says("Unlock the front door.")
        session, token = habitat.sessions.issue(mission_id=mission.id, runtime="hand-driven", model="none")
        habitat.missions.claim(mission.id, session.id, lease_seconds=120)
        ok, text = await mcp_call(s, token, "home_set", device="front_door_lock", setting="locked", value=False)
        assert not ok and "home.owner_only" in text
        assert habitat.approvals.list() == []                      # not approvable: no request is even recorded
        ok, text = await mcp_call(s, token, "home_set", device="study_lamp", setting="brightness", value=25)
        assert ok and '"simulated": true' in text
        changed = [e for e in habitat.ledger.read(kinds=[K.WORLD_CHANGED]) if e.actor == f"inhabitant:{session.id}"]
        assert changed and changed[-1].data["simulated"] is True


def turn_plan(outputs: list[dict]) -> list[tuple[str, dict]]:
    """The stand-in provider's 'model': orient, then answer by repeating how many earlier turns it can see."""
    steps: list[tuple[str, dict]] = [("orient", {})]
    if not outputs:
        return steps
    orient = tool_output_json(outputs[0])
    recent = orient["conversation"]["recent"]
    earlier = [m for m in recent if m["role"] == "inhabitant"]
    text = (f"I am the {orient['you']['runtime']} runtime. I can see {len(earlier)} earlier answer(s) in this "
            f"conversation, the first of them said by {earlier[0]['runtime'] if earlier else 'nobody yet'}.")
    return steps + [("say", {"text": text}), ("report", {"outcome": "done", "summary": "answered"})]


@contextlib.asynccontextmanager
async def stand_in_provider():
    port = free_port()
    app = Starlette(routes=[Route("/v1/responses", scripted_responses(turn_plan), methods=["POST"])])
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{port}/v1"
    finally:
        server.should_exit = True
        await task


async def test_the_conversation_continues_when_the_runtime_changes(tmp_path):
    """Turn one is answered by the Agents SDK runtime, turn two by the reference runtime. The second has never
    run before, yet it knows what was said - because the conversation lives in the habitat, not in either of them."""
    async with stand_in_provider() as base_url:
        s = offline_settings(tmp_path, provider="openai", openai_api_key="provider-key-" + "for-tests-only",
                             openai_base_url=base_url, model="gpt-6.2-sol", reasoning_effort="none",
                             runtimes=["openai-agents", "reference"])
        async with live_habitat(s) as (habitat, supervisor):
            habitat.conversation_runtime = "rotate"
            thread, _, _ = habitat.owner_says("First question.")
            await supervisor.drain()
            habitat.owner_says("Second question.", thread_id=thread.id)
            await supervisor.drain()

            replies = [m for m in habitat.conversations.messages(thread.id) if m.role == "inhabitant"]
            assert [m.runtime for m in replies] == ["openai-agents", "reference"]
            assert len({m.session_id for m in replies}) == 2
            assert "0 earlier answer" in replies[0].text
            assert "1 earlier answer(s)" in replies[1].text and "said by openai-agents" in replies[1].text
