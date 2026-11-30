#!/usr/bin/env python3
"""Reproduce the kill switch and runtime replacement, unattended, and export the trace.

    python scripts/kill_and_replace.py SOURCE_FILE --export traces/live/kill-and-replace.jsonl
        [--kill-after vault_write_note] [--offline]

Starts a habitat, drops SOURCE_FILE in the inbox, and lets the first runtime in the rotation work. The moment
the named capability completes, the kill switch is triggered exactly as the console button triggers it. Then
the switch is reset and the habitat is left alone: the supervisor summons the *next* runtime in the rotation,
which must finish the mission from habitat state without repeating what already landed.

Live by default (needs OPENAI_API_KEY and spends a little); --offline uses the scripted inhabitant instead.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from habitat.app import build_habitat, create_app  # noqa: E402
from habitat.cli import serving  # noqa: E402
from habitat.config import Settings  # noqa: E402
from habitat.contracts import K  # noqa: E402
from habitat.inhabitants import Supervisor  # noqa: E402
from habitat.world import seed_world  # noqa: E402


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("--export", required=True)
    ap.add_argument("--kill-after", help="capability whose completion triggers the kill "
                                         "(default: vault_write_note live, source_read with --offline)")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--profile", default="researcher")
    args = ap.parse_args()

    # The scripted inhabitant finishes within milliseconds of writing, so offline the trigger is earlier.
    args.kill_after = args.kill_after or ("source_read" if args.offline else "vault_write_note")
    s = Settings.from_env()
    s.home = Path(tempfile.mkdtemp(prefix="kill-and-replace-"))
    s.port = 8659
    if args.offline:
        s.provider, s.openai_api_key, s.web_provider, s.runtimes = "none", None, "fixture", ["scripted"]
    elif len(s.runtimes) < 2:
        raise SystemExit("configure at least two runtimes (HABITAT_RUNTIMES=openai-agents,reference)")

    habitat = build_habitat(s)
    seed_world(s.home, habitat.memory, profile=args.profile)
    supervisor = Supervisor(habitat, runtimes=s.runtimes)
    async with serving(create_app(habitat), s):
        (s.inbox_path / Path(args.source).name).write_bytes(Path(args.source).read_bytes())
        running = asyncio.create_task(supervisor.step())

        while not running.done():                                  # wait for the trigger point
            done = [e for e in habitat.ledger.read(kinds=[K.CAPABILITY_COMPLETED]) if e.data["capability"] == args.kill_after]
            if done:
                break
            await asyncio.sleep(0.02)
        if running.done():
            print(f"the mission finished before '{args.kill_after}' completed; nothing was killed")
        else:
            for _ in range(400):                                   # let the next call get under way, then pull the plug
                if habitat.calls.in_flight():
                    break
                await asyncio.sleep(0.01)
            report = await habitat.kill.trigger(reason=f"demonstration: kill switch pressed right after {args.kill_after}",
                                                actor="owner")
            if not report.sessions_revoked:
                print("note: the inhabitant had already finished when the switch was triggered; nothing was running to stop")
            print("KILL:", json.dumps({"sessions_revoked": len(report.sessions_revoked),
                                       "calls_cancelled": [f"{c.kind}:{c.name}" for c in report.calls_cancelled],
                                       "processes_terminated": len(report.processes_terminated),
                                       "missions_released": len(report.missions_released),
                                       "duration_ms": report.duration_ms}))
            await running
            habitat.kill.reset(actor="owner")
            await supervisor.drain()

    events = habitat.ledger.read()
    Path(args.export).parent.mkdir(parents=True, exist_ok=True)
    habitat.ledger.export_jsonl(args.export)
    mission = habitat.missions.list()[0]
    notes = sorted(p.name for p in (s.vault_path / "sources").glob("*.md"))
    print(json.dumps({
        "mission_state": mission.state.value, "attempts": mission.attempt,
        "runtimes": [e.data["runtime"] for e in events if e.kind == K.SESSION_ISSUED],
        "notes_in_vault": notes,
        "note_writes_completed": sum(1 for e in events if e.kind == K.CAPABILITY_COMPLETED and e.data["capability"] == "vault_write_note"),
        "verified": [e.data["passed"] for e in events if e.kind == K.MISSION_VERIFIED],
        "spent_usd": round(sum(e.data.get("cost_usd", 0) for e in events if e.kind == K.INFERENCE_SETTLED)
                           + sum(e.data.get("charged_usd", 0) for e in events if e.kind == K.INFERENCE_ABORTED), 4),
        "trace": args.export, "vault": str(s.vault_path),
    }, indent=2))
    habitat.db.close()
    return 0 if mission.state.value == "completed" and len(notes) == 1 else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
