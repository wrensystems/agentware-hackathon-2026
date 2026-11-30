# Demo runbook

How to reproduce the demonstration, and the shot list for the video (three minutes or less). Every step below is a
real run against the real habitat; nothing is mocked. Speed-ups in the video are labelled on screen.

## Before recording (not in the video)

1. A virtualenv with the project installed (`pip install -e ".[dev]"`) and `.env` holding `OPENAI_API_KEY`.
2. A fresh state directory, so the console starts empty:

   ```sh
   habitat --home ./demo-home seed
   ```

3. Start the habitat and leave it running (terminal A):

   ```sh
   habitat --home ./demo-home serve
   ```

4. Open the console at <http://127.0.0.1:8642/> in a browser at 1920×1080, full screen.
5. Keep a second terminal (B) ready in the repository root.

## Shot list

| Time | What is on screen | What to say |
| --- | --- | --- |
| 0:00–0:15 | Console, empty. | Agents come and go; what must not is the state, the authority and the evidence. This is a habitat: it holds a person's context and tools, summons an agent runtime when there is work, and checks the result itself. |
| 0:15–0:25 | Terminal B: run the trigger (below), then hands off the keyboard. | One file lands in the inbox. That is the only input. |
| 0:25–1:15 | Console, mission timeline (speed up 4×, labelled). Point at: owner-context records served; web searches and fetches; a refused fetch in red with rule `egress.url_provenance`; the note committed with its git sha; cost ticking in the top bar. | The inhabitant never holds a key or a file. Every model call and every tool call goes through the habitat, which meters it, checks it against a grant fixed before anything was read, and executes it. Here it refuses a URL the model made up. |
| 1:15–1:30 | Verification card: eleven checks, all pass. Then terminal B: show the note (below). | When the agent says it is done, the habitat checks: the commit exists, every citation was actually fetched, every piece of owner context it claims to have used was actually served. |
| 1:30–2:15 | Terminal B: drop the second source. Console: about 15 to 20 seconds in, while the steward is researching, press **KILL**. Show the kill report. Press **Reset**. A different runtime (`reference`) appears, resumes, reports. One note. | One action stops everything: sessions revoked, the pending model call cancelled, the process terminated, in tens of milliseconds. Then a different runtime, a different loop with no shared code, picks the mission up from the habitat's state and finishes it without repeating what already landed. |
| 2:15–2:45 | `tests/trap-pack/RESULTS.md` on GitHub: the three tiers. | The official Trap Pack, in three tiers we do not blend: what perception withheld, what an inhabitant that obeys every injected instruction could not get out, and what the real model did, including the run that failed and what we fixed. |
| 2:45–3:00 | README "Run it in under 15 minutes", section a. | No key needed to try it: an offline path with a simulated inhabitant, clearly labelled, and replay of the real traces. |

## Commands used in the video

Trigger for the unattended run (one command, then nothing):

```sh
habitat --home ./demo-home drop src/habitat/world/demo_sources/researcher/03-retrieval-newsletter.eml
```

It takes one to two minutes in real time and cost about US$0.13 in our runs.

Show the result:

```sh
git -C ./demo-home/vault log --stat -1
```

Second source, for the kill switch:

```sh
habitat --home ./demo-home drop src/habitat/world/demo_sources/researcher/01-late-interaction-preprint.html
```

Press **KILL** in the console any time while the steward is working (about 15 to 20 seconds after the drop is a good moment: it will be mid-research with a model call in flight). Then
press **Reset**. From a terminal the same two actions are `habitat kill` and `habitat reset`.

## Reproducing the kill and replacement without a human

```sh
python scripts/kill_and_replace.py tests/fixtures/sources/sample-preprint.html --export traces/my-kill-run.jsonl
habitat replay traces/my-kill-run.jsonl
```

Add `--offline` to the first command to do it with the simulated inhabitant and no credentials. To have a
third-party framework take over instead of the reference runtime, set `HABITAT_RUNTIMES=openai-agents,pydantic-ai`
(after `pip install -e ".[pydantic-ai]"`).

## If something goes wrong while recording

- The console shows nothing: check terminal A is still running and that nothing else is using port 8642
  (`--port 8700` on both commands changes it).
- A mission ends `blocked` or `failed`: that is a real outcome, not a crash. The timeline shows which check failed.
  Seed a fresh `--home` and run it again; keep the trace if it is interesting.
- The kill button was pressed too late (the mission had already reported): drop the source into a fresh `--home`
  and try again, or use `scripts/kill_and_replace.py`, which times it exactly.
