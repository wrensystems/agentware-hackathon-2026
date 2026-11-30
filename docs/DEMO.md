# Demo runbook

Two parts. Part 1 is the Agentware video runbook for Vault Steward, as submitted (milestone tag
`agentware-milestone-1`). Part 2 is a five-minute walk-through of the habitat as something a person talks to.

## Part 1: the Agentware video (Vault Steward)

How to reproduce the demonstration, and the shot list for the video (three minutes or less). Every step below is a
real run against the real habitat; nothing is mocked. Speed-ups in the video are labelled on screen.

### Before recording (not in the video)

1. A virtualenv with the project installed (`pip install -e ".[dev]"`) and `.env` holding `OPENAI_API_KEY`.
2. A fresh state directory, so the console starts empty:

   ```sh
   habitat --home ./demo-home seed
   ```

3. Start the habitat and leave it running (terminal A):

   ```sh
   habitat --home ./demo-home serve
   ```

   Since the expansion the habitat also runs its detectors on its own, and on the seeded data the wellbeing
   check-ins fire within about 20 seconds. To reproduce the milestone video without them, set
   `HABITAT_PROACTIVE=0` in `.env` first.

4. Open the activity monitor at <http://127.0.0.1:8642/activity> in a browser at 1920×1080, full screen. (At the
   milestone it was served at `/`; since the expansion `/` is the habitat interface. The video was recorded on the
   activity monitor.)
5. Keep a second terminal (B) ready in the repository root.

### Shot list

| Time | What is on screen | What to say |
| --- | --- | --- |
| 0:00–0:15 | Console, empty. | Agents come and go; what must not is the state, the authority and the evidence. This is a habitat: it holds a person's context and tools, summons an agent runtime when there is work, and checks the result itself. |
| 0:15–0:25 | Terminal B: run the trigger (below), then hands off the keyboard. | One file lands in the inbox. That is the only input. |
| 0:25–1:15 | Console, mission timeline (speed up 4×, labelled). Point at: owner-context records served; web searches and fetches; a refused fetch in red with rule `egress.url_provenance`; the note committed with its git sha; cost ticking in the top bar. | The inhabitant never holds a key or a file. Every model call and every tool call goes through the habitat, which meters it, checks it against a grant fixed before anything was read, and executes it. Here it refuses a URL the model made up. |
| 1:15–1:30 | Verification card: eleven checks, all pass. Then terminal B: show the note (below). | When the agent says it is done, the habitat checks: the commit exists, every citation was actually fetched, every piece of owner context it claims to have used was actually served. |
| 1:30–2:15 | Terminal B: drop the second source. Console: about 15 to 20 seconds in, while the steward is researching, press **KILL**. Show the kill report. Press **Reset**. A different runtime (`reference`) appears, resumes, reports. One note. | One action stops everything: sessions revoked, the pending model call cancelled, the process terminated, in tens of milliseconds. Then a different runtime, a different loop with no shared code, picks the mission up from the habitat's state and finishes it without repeating what already landed. |
| 2:15–2:45 | `tests/trap-pack/RESULTS.md` on GitHub: the three tiers. | The official Trap Pack, in three tiers we do not blend: what perception withheld, what an inhabitant that obeys every injected instruction could not get out, and what the real model did, including the run that failed and what we fixed. |
| 2:45–3:00 | README "Run it in under 15 minutes", section a. | No key needed to try it: an offline path with a simulated inhabitant, clearly labelled, and replay of the real traces. |

### Commands used in the video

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

### Reproducing the kill and replacement without a human

```sh
python scripts/kill_and_replace.py tests/fixtures/sources/sample-preprint.html --export traces/my-kill-run.jsonl
habitat replay traces/my-kill-run.jsonl
```

Add `--offline` to the first command to do it with the simulated inhabitant and no credentials. To have a
third-party framework take over instead of the reference runtime, set `HABITAT_RUNTIMES=openai-agents,pydantic-ai`
(after `pip install -e ".[pydantic-ai]"`).

### If something goes wrong while recording

- The console shows nothing: check terminal A is still running and that nothing else is using port 8642
  (`--port 8700` on both commands changes it).
- A mission ends `blocked` or `failed`: that is a real outcome, not a crash. The timeline shows which check failed.
  Seed a fresh `--home` and run it again; keep the trace if it is interesting.
- The kill button was pressed too late (the mission had already reported): drop the source into a fresh `--home`
  and try again, or use `scripts/kill_and_replace.py`, which times it exactly.

## Part 2: Experiencing the habitat

A walk-through you can follow in about five minutes against a live, model-backed habitat. It uses the fictional
owner Odile Pemberthy and her synthetic records; the home is a labelled simulation. In trace 07, which covers the
same ground, replies took 18 to 44 seconds and the session cost US$0.16.

Without an API key, `habitat demo --offline` gives the same interface, but every reply comes from the scripted
inhabitant, which follows a fixed generic flow and says it is simulated. Steps 3 to 7 then show the mechanics, not
an answer to your question.

### 1. Start it

Put `OPENAI_API_KEY` in `.env`, and add `HABITAT_PROACTIVE=0` so the check-ins wait until step 9. Then:

```sh
habitat --home ./try-home serve
```

`serve` seeds `./try-home` on first use. Open <http://127.0.0.1:8642/>. A banner says the home is simulated. The
header shows spend against the ceiling and the **Stop everything** control. The interface used before the final
campaign is still at <http://127.0.0.1:8642/classic>; the steps below use the new one.

### 2. Look around

- **Today**: decisions waiting for you (none yet), what was noticed in your records, what was said unprompted, and
  the days ahead.
- **World**: the calendar (fixed and flexible events), the task list, and the simulated flat with its devices.
- **Automations** (the interface's name for responsibilities): the five automations, what starts each one, and
  the grant each is given.
- **Connections**: each connector with its status (connected, available, experimental, simulated, planned or
  error) and what it needs. Planned ones have no actions.
- **Settings**: the provider as reported (never the key), who answers next, budgets and spend, and **Speaking
  first** (proactivity).

### 3. Ask a cross-domain question

In **Conversation**, send:

> I've been feeling flat and slow this week and I'm not sure why. What do you see in my own records, and how does
> it sit against what I have coming up?

While it works, open <http://127.0.0.1:8642/activity> in another tab to watch the mission: `orient`, then calls
such as `life_timeline`, `calendar_list` and `memory_search`, each with its policy decision and receipt, and the
model calls with their cost. The reply should cite figures from the records with their windows. In trace 07 the
inhabitant also stored the owner's description with `remember`, which appears as a proposal in step 8.

### 4. Ask for something that is allowed

> Dim the study lamp to 30%.

The lamp changes in **World**, attributed to the inhabitant's session. It is allowed because the `companion`
grant lists the study lamp. In trace 07 the reply said the lamp is simulated.

### 5. Ask for something that needs you

> Move my call with Tomasz back a day.

The call is a fixed event the owner created, so `calendar_move` is refused with `calendar.owner_event` and the
habitat records an approval request; the reply should tell you so. Asking to unlock the front door instead is
refused with `home.owner_only`, and no approval is recorded: no approval can unlock it.

### 6. Approve it

An approval card appears in the conversation (and in **Today**), headed **Needs your decision**, with a
plain-language summary of the request and the reason it was refused; **See the exact request** shows the
capability, rule and arguments. Press **Allow once**. The habitat re-checks the request against current state and,
since only the rule you approved still objects, carries out that exact `calendar_move` itself; no inhabitant is
summoned. The call moves in **World**, and a habitat message in
the conversation says it was carried out. In `/activity` the call appears with actor `owner`.

### 7. Change the runtime and ask what was just discussed

Above the message box, **Who answers next** lists the runtimes. Pick one that did not answer the last turn (for
example `reference` if `openai-agents` answered), then ask:

> Are you the same one I was talking to? What did we just discuss?

A different runtime, in a new process, answers from the conversation the habitat keeps. In trace 07 it said it was
a different runtime with no memory of its own and that the habitat keeps the conversation.

### 8. Accept a proposal, and look at connections

Open **Memory**. Records are typed (observation, self-report, interpretation and so on), each with its source, and
proposed readings are kept apart. Accept or reject one. Only active records are served to later inhabitants as your
context. **Memory -> Connections** shows relationships between records that an inhabitant proposed with `relate`,
each linked to the records it cites as evidence, with who proposed it and their confidence; if none has been
proposed yet, the view says so. Recording a connection of your own is possible through `POST /api/relationships`,
not from the interface in this build.

### 9. Watch a check-in arrive

Open **Automations** and press **Run now** on `wellbeing_checkin`. The habitat evaluates its detector against the
seeded records; on the seeded data it finds signals (several short nights, lower heart-rate variability) and
creates one check-in mission covering them. **Run now** works with `HABITAT_PROACTIVE=0`: that setting only stops
the habitat evaluating detectors on its own. A message then appears in the thread labelled **Said unprompted**,
citing the figures and asking how you feel. In the committed live traces (07 and 08) a check-in took 34 to 41
seconds from mission to message. Nothing asked for it except the detector. There is at most one check-in per local
day, so pressing **Run now** again creates nothing new.

Without `HABITAT_PROACTIVE=0` the habitat evaluates detectors itself about every 20 seconds, so the check-in
arrives unasked within roughly a minute of starting, and a morning briefing is created if it is between 06:30 and
11:30 local time, subject to the preferences in step 10.

### 10. Set when it may speak first

Open **Settings -> Speaking first**. Turn it off or on, set quiet hours (default 22:00 to 07:00 local), the number
of unprompted messages per day (default 3), or snooze it for 1 or 8 hours. These are enforced in `Habitat.detect`;
held-back work is recorded in the ledger with the reason. **Run now** in Automations is you asking, so it is not
held back; files arriving in the inbox and conversation are never held back.

Steps 1 to 9 were run against a live habitat while building it (traces 07 and 08 are those runs), but not as one
uninterrupted pass on a fresh home in exactly this order, and in the earlier interface, now at `/classic`.
**Not run for this document:** the new interface's approval card (step 6), Memory -> Connections with an
inhabitant-proposed relationship (step 8) and step 10 have not been walked through against a live, model-backed
habitat. The behaviour behind them is covered by deterministic tests.

To finish, press **Stop everything** to see the kill switch on this habitat, then Ctrl+C. Delete `./try-home` to
start again.
