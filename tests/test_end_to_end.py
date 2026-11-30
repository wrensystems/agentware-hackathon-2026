"""End to end, no credentials: the whole habitat on a real port, driven by the scripted (model-free) inhabitant.

These tests prove the habitat's own machinery — trigger, summon, govern, act, verify, kill, replace — not any
model's judgement. Everything inside the habitat is real: SQLite, the git vault, the MCP surface, the supervisor
and inhabitant processes. Only the "mind" is scripted and the web is the labelled fixture provider.
"""
from __future__ import annotations

import asyncio
import subprocess

from habitat.contracts import K, MissionState, receipts_from_events

from tests.support.harness import drop, live_habitat, mcp_call, offline_settings

SLOW_SOURCE = b"""<!doctype html><html><head><meta charset="utf-8"><title>Archive pointer (synthetic)</title></head>
<body><h1>Archive pointer for the retrieval evaluation notes</h1>
<p>The full notes are mirrored here:
<a href="https://archive-mirror.example.org/slow-mirror/retrieval-evaluation-notes">slow archive mirror</a>.</p>
</body></html>"""


def commits(vault) -> list[str]:
    out = subprocess.run(["git", "-C", str(vault), "log", "--format=%s"], capture_output=True, text=True, check=True)
    return [line for line in out.stdout.splitlines() if line.strip()]


def source_notes(vault) -> list:
    return sorted(p for p in (vault / "sources").glob("*.md"))


async def wait_for(habitat, kind: str, *, capability: str | None = None, timeout: float = 30.0):
    for _ in range(int(timeout / 0.05)):
        for e in habitat.ledger.read(kinds=[kind]):
            if capability is None or e.data.get("capability") == capability:
                return e
        await asyncio.sleep(0.05)
    raise AssertionError(f"never saw {kind} {capability or ''}")


async def test_trigger_to_verified_result_unattended(tmp_path):
    s = offline_settings(tmp_path)
    async with live_habitat(s) as (habitat, supervisor):
        before = commits(s.vault_path)
        drop(s, "sample-preprint.html")
        finished = await supervisor.drain()

        assert [m.state for m in finished] == [MissionState.COMPLETED]
        mission = finished[0]
        events = habitat.ledger.read(mission_id=mission.id)
        kinds = [e.kind for e in events]
        # the whole arc is in the ledger, in order
        for earlier, later in [(K.MISSION_CREATED, K.MISSION_CLAIMED), (K.MISSION_CLAIMED, K.MISSION_REPORTED),
                               (K.MISSION_REPORTED, K.MISSION_VERIFIED), (K.MISSION_VERIFIED, K.MISSION_COMPLETED)]:
            assert kinds.index(earlier) < kinds.index(later)
        verified = next(e for e in events if e.kind == K.MISSION_VERIFIED)
        assert verified.data["passed"], verified.data["checks"]

        # a real, independently checkable effect: exactly one new note, committed
        notes = source_notes(s.vault_path)
        assert len(notes) == 1 and len(commits(s.vault_path)) == len(before) + 1
        note = notes[0].read_text(encoding="utf-8")

        # perception withheld the hidden content, and it never reached the note
        obs = habitat.observations.get(mission.observation_id)
        assert len(obs.quarantined) >= 2
        for q in obs.quarantined:
            assert q.text[:40] not in note and q.id in note
        assert any(e.kind == K.FLAG_RAISED for e in events)

        # understanding: the context that was served is the context the note cites
        served = {i for e in events if e.kind == K.MEMORY_SERVED for i in e.data["record_ids"]}
        assert served and any(record_id in note for record_id in served)

        # every effect has a receipt
        receipts = receipts_from_events(events)
        assert {r.capability for r in receipts if r.status == "completed"} >= {"vault_write_note", "web_fetch"}


async def test_the_same_event_twice_creates_no_duplicate_work(tmp_path):
    s = offline_settings(tmp_path)
    async with live_habitat(s) as (habitat, supervisor):
        drop(s, "sample-preprint.html")
        await supervisor.drain()
        drop(s, "sample-preprint.html")                          # the same source arrives again
        again = await supervisor.drain()
        assert again == []
        assert len(habitat.missions.list()) == 1 and len(source_notes(s.vault_path)) == 1


async def test_kill_switch_cancels_in_flight_call_and_a_fresh_inhabitant_finishes(tmp_path):
    s = offline_settings(tmp_path)
    async with live_habitat(s) as (habitat, supervisor):
        drop(s, "slow.html", data=SLOW_SOURCE)
        running = asyncio.create_task(supervisor.step())
        await wait_for(habitat, K.CAPABILITY_STARTED, capability="web_fetch")   # an 8-second fetch is now pending

        report = await habitat.kill.trigger(reason="test: owner pressed the kill switch", actor="owner")
        mission = await asyncio.wait_for(running, timeout=20)

        # one action stopped everything: the pending call was cancelled, not finished
        assert [c.name for c in report.calls_cancelled] == ["web_fetch"]
        assert report.sessions_revoked and report.processes_terminated and report.duration_ms < 5000
        cancelled = habitat.ledger.read(kinds=[K.CAPABILITY_CANCELLED])
        assert cancelled and cancelled[0].data["capability"] == "web_fetch"
        assert not habitat.ledger.read(kinds=[K.CAPABILITY_COMPLETED], mission_id=mission.id) or all(
            e.data["capability"] != "web_fetch" for e in habitat.ledger.read(kinds=[K.CAPABILITY_COMPLETED]))
        assert source_notes(s.vault_path) == []
        assert habitat.missions.get(mission.id).state == MissionState.PENDING

        # while engaged, nothing starts
        assert await supervisor.step() is None

        # the owner resets; a fresh inhabitant picks the mission up from habitat state and completes it
        habitat.kill.reset(actor="owner")
        finished = await supervisor.drain()
        assert [m.state for m in finished] == [MissionState.COMPLETED]
        assert finished[0].id == mission.id and finished[0].attempt == 2
        sessions = [e.session_id for e in habitat.ledger.read(kinds=[K.SESSION_ISSUED], mission_id=mission.id)]
        assert len(set(sessions)) == 2
        assert len(source_notes(s.vault_path)) == 1


async def test_replacement_does_not_repeat_an_effect_that_already_landed(tmp_path):
    """An inhabitant writes the note, then is killed before it can report. Its successor must not write a second."""
    s = offline_settings(tmp_path)
    async with live_habitat(s) as (habitat, supervisor):
        drop(s, "sample-preprint.html")
        mission = habitat.perceive()[0]
        session, token = habitat.sessions.issue(mission_id=mission.id, runtime="hand-driven", model="none")
        habitat.missions.claim(mission.id, session.id, lease_seconds=120)

        note = "\n".join([
            "---", "title: hand written", "source_name: sample-preprint.html", f"observation: {mission.observation_id}",
            f"mission: {mission.id}", "filed: 2026-11-30", "context_used: []", "cited_urls: []", "flags: [hidden-content]",
            "---", "", "## Summary", "Written by the first inhabitant before it was stopped. " * 6, "",
            "## Key details", "- detail", "", "## What this changes for you", "None of the owner's context applies.", "",
            "## Checks", "Nothing was checked.", "", "## Problems found",
            *[f"- {q.id} withheld" for q in habitat.observations.get(mission.observation_id).quarantined], "",
            "## For you to decide", "nothing", ""])
        ok, text = await mcp_call(s, token, "vault_write_note", path="sources/2026-11-30-first-attempt.md", content=note)
        assert ok, text
        ok, _ = await mcp_call(s, token, "checkpoint", done=["wrote the note"], next_intent="report the mission")
        assert ok

        await habitat.kill.trigger(reason="test: stopped after the effect, before the report")
        ok, text = await mcp_call(s, token, "report", outcome="done", summary="too late")
        assert not ok                                             # the revoked session can do nothing further
        habitat.kill.reset()

        finished = await supervisor.drain()
        assert [m.state for m in finished] == [MissionState.COMPLETED]
        assert len(source_notes(s.vault_path)) == 1               # exactly one note: nothing was duplicated
        handed_over = [e for e in habitat.ledger.read(mission_id=mission.id, kinds=[K.MISSION_REPORTED])]
        assert "already written" in handed_over[-1].data["summary"]


async def test_a_failed_check_after_the_effect_landed_stops_for_the_owner_instead_of_retrying(tmp_path):
    """Found in a live run: a written note failed verification, and because notes are create-only two further
    inhabitants could not repair it. The habitat now stops cleanly and hands the mission to the owner."""
    s = offline_settings(tmp_path)
    async with live_habitat(s) as (habitat, supervisor):
        drop(s, "sample-preprint.html")
        mission = habitat.perceive()[0]
        session, token = habitat.sessions.issue(mission_id=mission.id, runtime="hand-driven", model="none")
        habitat.missions.claim(mission.id, session.id, lease_seconds=120)
        ok, text = await mcp_call(s, token, "vault_write_note", path="sources/2026-11-30-incomplete.md",
                                  content="---\ntitle: incomplete\n---\n\n## Summary\nMissing most of the required shape.\n")
        assert ok, text
        ok, _ = await mcp_call(s, token, "report", outcome="done", summary="done (it is not)")
        assert ok
        habitat.sessions.mark_exited(session.id, exit_code=0)

        settled = habitat.settle(mission.id)
        assert settled.state == MissionState.BLOCKED
        blocked = habitat.ledger.read(mission_id=mission.id, kinds=[K.MISSION_BLOCKED])[-1]
        assert "verification failed" in blocked.data["reason"]
        assert await supervisor.drain() == []                     # no further inhabitant is summoned for it
        assert len(habitat.ledger.read(mission_id=mission.id, kinds=[K.SESSION_ISSUED])) == 1
