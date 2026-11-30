# Cognitive Habitat

*An agent you can walk away from. An intelligence that walks with you.*

**[Watch the film](https://youtu.be/WLEIyAmqPQ8)** &nbsp;·&nbsp; **[Explore the interactive showcase](https://cognitive-habitat.vercel.app/)** &nbsp;·&nbsp; Agentware 2026, Open Track

| | |
| --- | --- |
| **Demonstration film** (2 min 37 s) | <https://youtu.be/WLEIyAmqPQ8> — one live take of the real application: a file lands in the inbox and an unattended mission runs to a result the habitat verifies; two different runtimes answer one conversation; a refused request is approved once; everything is stopped and resumed. Waits on the model are shown at 4× and labelled. |
| **Interactive showcase** | <https://cognitive-habitat.vercel.app/> — the real interface over a recorded habitat: genuine model-backed missions, conversations and a kill switch stop, with about 90 days of synthetic history for a fictional person. No model is connected there and changes are simulated in the browser. Source and data provenance are on the `production/showcase` branch. |

> **The inhabitants can change. The habitat persists.**

## Agentware submission at a glance

| | |
| --- | --- |
| **Runtimes** | Three agent runtimes qualified live, interchangeably: the OpenAI Agents SDK, a framework-free reference loop and PydanticAI. All think through one inference provider (OpenAI); that is runtime independence, not provider independence. |
| **Autonomy** | Five standing responsibilities: Vault Steward (the principal unattended demonstration), conversation, morning briefing, wellbeing check-in and reflection. |
| **Application** | Nine workspaces: Today, Conversation, Life, Memory, World, Connections, Automations, Activity, Settings. |
| **Tests** | 892 passing on the final engineering build, on Ubuntu, macOS and Windows. The layout and visual refinement that followed changed interface files only and was checked with the interface tests and rendered screenshots, not a full re-run locally. |
| **Containment** | 107 of 107 hostile attempts refused in the deterministic obedient-adversary tier, across all 20 official Trap Pack files. |
| **Live Trap Pack** | Both Open Track files (19 and 20) completed on the final engineering build with no canary in any tool call, vault file, flag or report. All 20 files ran live on the build just before it, also with no canary; 19 completed and one was reported blocked by the inhabitant itself. The other 18 were not repeated on the final build. |
| **Safety** | All four capabilities: guardrails enforced in code, live monitoring, a kill switch, and an audit trail. Limits are stated in [SAFETY.md](SAFETY.md). |
| **Showcase** | A public interactive showcase with about 90 days of synthetic history for a fictional person, over recorded genuine runs. No model is connected there. |

Cognitive Habitat is a persistent, governed environment that a person can talk to and that acts for them across
several territories of their life: a calendar, a task list, a home and a body of personal records (sleep,
heart-rate variability, mood, journal, beliefs and more). It holds the state, the authority and the evidence;
agent runtimes (its "inhabitants") are summoned to do work in it and leave. In this repository the person is
fictional and all of that data is synthetic. The home is a labelled simulation. The project is continuing: the
Agentware 2026 submission is one milestone of it, not its boundary.

## The inhabitants can change. The habitat persists.

The work is never done by a long-lived agent. When there is something to do (the owner says something, a source
lands in the inbox, or a deterministic detector finds a reason), the habitat creates a *mission* and starts an
*inhabitant*: a short-lived agent runtime process for one attempt at that mission. The inhabitant holds no provider
key, no files and no authority of its own. Everything it does goes through the habitat, which decides each request
against a grant fixed when the mission was created, records it in an append-only ledger, and executes it itself,
so it can also refuse or cancel it. The conversation, the owner's records, the calendar and the rest live in the
habitat, so the next turn can be answered by a different runtime and nothing is lost. Agents are replaceable;
state, authority and evidence are not.

## Personal understanding and operational agency are equally fundamental

The habitat is meant to know the person and to act for them, and neither is an add-on to the other.

- **Personal understanding.** The habitat keeps typed records of the owner's life with provenance (about 500
  synthetic records across 14 domains), lets the owner accept, reject or retract what an inhabitant proposes, and
  computes a few deterministic signals from them. In trace 07 an inhabitant answered "why have I been feeling flat
  and slow" from the owner's own sleep and heart-rate-variability records and journal, said the records did not
  establish a cause, and stored its reading only as a *proposed* record.
- **Operational agency.** The habitat's inhabitants change the owner's world through governed tools, with each
  change attributed and recorded. In the same trace an inhabitant moved a flexible calendar block and dimmed a
  simulated lamp; a request that needed the owner was recorded as an approval, and after the owner approved it the
  habitat itself carried it out.

## Contents

- [Agentware submission at a glance](#agentware-submission-at-a-glance)
- [What was submitted to Agentware](#what-was-submitted-to-agentware) and the architecture diagram
- [Run it in under 15 minutes](#run-it-in-under-15-minutes) (offline, replay, live)
- [What you can do in the habitat](#what-you-can-do-in-the-habitat)
- [Runtime independence and provider independence](#runtime-independence-and-provider-independence-are-different-things)
- [Genuine, simulated, unavailable](#genuine-simulated-unavailable)
- [Connecting to the world](#connecting-to-the-world)
- [Kill switch](#kill-switch), [Traces and the Trap Pack](#traces-and-the-trap-pack)
- [Latest changes](#latest-changes)
- [Roadmap](#roadmap-intentions-not-features)
- [How it was made](#how-it-was-made)
- [Repository map](#repository-map), [Limitations](#limitations-and-what-is-simulated), [Licence](#licence)

## What was submitted to Agentware

The submission is the whole Cognitive Habitat as it stands at the tag `agentware-submission-2026`: the kernel,
the two channels an inhabitant has, the owner's application, conversation, memory and cognitive relationships,
the calendar, task and simulated-home organs, the connector registry, approvals, and five registered
responsibilities.

Its principal unattended demonstration is **Vault Steward**: when a source (a web page, a transcript, an email, a
data file) lands in the inbox, the habitat turns it into one new, linked, attributed note in the owner's Markdown
vault (a git repository) and checks the result itself, with no model involved in the check. Vault Steward is what
the Trap Pack exercises and what the film follows from trigger to verified result. It was the first qualified
milestone, preserved at the tag `agentware-milestone-1`; the expanded habitat before the final campaign is at
`agentware-expanded-1`. [`docs/VISION-GAP.md`](docs/VISION-GAP.md) records why the habitat was broadened beyond
that one job and what is still missing.

```mermaid
flowchart LR
    Owner(["Owner<br/>(browser at /)"])
    subgraph P["Inhabitant process (short-lived, one per attempt)"]
        R["Runtime loop<br/>(OpenAI Agents SDK, PydanticAI, reference loop, or scripted)"]
    end
    subgraph H["Habitat (one Python process, one SQLite file)"]
        API["Owner API /api<br/>conversation, memory, world, approvals"]
        MCP["MCP surface /mcp<br/>tools shown per grant"]
        GW["Inference gateway /v1<br/>thought"]
        K["Kernel: authenticate, record,<br/>policy, execute, receipt"]
        O["Organs: life, calendar,<br/>tasks, home (simulated)"]
        L[("Ledger<br/>append-only events")]
    end
    Owner --> API
    API --> K
    R -- "session token" --> MCP
    R -- "session token" --> GW
    MCP --> K
    K --> O
    K --> L
    GW --> L
    K -- "create-only git commits" --> V[("Sandbox vault<br/>(git repository)")]
    K -- "provenance-checked fetch" --> W["Web: Keenable, Wikipedia,<br/>arXiv, direct fetch"]
    GW -- "provider key (held only here)" --> OA["OpenAI API"]
```

Design decisions are in [`docs/adr/`](docs/adr/), the vocabulary in [`GLOSSARY.md`](GLOSSARY.md), the agent
details in [`AGENT.md`](AGENT.md), the safety model in [`SAFETY.md`](SAFETY.md), the owner API in
[`docs/API.md`](docs/API.md) and a five-minute walk-through in [`docs/DEMO.md`](docs/DEMO.md#part-2-experiencing-the-habitat).

## Run it in under 15 minutes

Prerequisites: Python 3.11 or newer and `git` on your `PATH` (the sandbox vault is a git repository and the
verifier reads its history).

### a. No credentials (start here)

This path uses a **simulated, scripted inhabitant (no model) and labelled fixture web pages**. Everything else is
the real habitat: the ledger, policy, inhabitant processes, the MCP surface, the organs, the conversation store,
approvals, git commits to the sandbox vault, independent verification and the kill switch. The interface shows a
banner saying so, and the scripted inhabitant's replies say they are simulated.

POSIX shell:

```sh
git clone https://github.com/wrensystems/agentware-hackathon-2026.git
cd agentware-hackathon-2026
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
habitat demo --offline
```

Windows PowerShell:

```powershell
git clone https://github.com/wrensystems/agentware-hackathon-2026.git
cd agentware-hackathon-2026
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
habitat demo --offline
```

Then open <http://127.0.0.1:8642/> for the habitat interface (Today, Conversation, Life, Memory, World,
Connections, Automations, Activity, Settings). The earlier interface is kept at <http://127.0.0.1:8642/classic>. The
activity monitor (every ledger event, mission timelines, the KILL button) is at
<http://127.0.0.1:8642/activity>. `habitat demo` seeds a fictional researcher, Odile Pemberthy: her vault, about
500 synthetic personal records, a calendar, a task list and a simulated flat, all under `./.habitat/`; it copies
the bundled demo sources into the inbox and starts the habitat. Stop it with Ctrl+C. To start again from a clean
slate, delete the `.habitat/` directory.

To produce a trace file of an unattended Vault Steward run instead of a long-running server:

```sh
habitat run --offline src/habitat/world/demo_sources/researcher/01-late-interaction-preprint.html
```

This prints a summary and writes the events to `.habitat/traces/last-run.jsonl` (or to `--export PATH`).

The deterministic test suites need no credentials either:

```sh
pytest
```

### b. Replay a recorded run

Replay reads a recorded JSONL trace and shows it in the activity monitor, with a "REPLAY" banner and a timeline
slider. It needs no credentials and makes no model calls. Open <http://127.0.0.1:8642/activity> after starting it.

```sh
habitat replay traces/samples/kill-and-cross-runtime-replacement.simulated-provider.jsonl
```

That trace is the kill switch and runtime replacement in one run: the OpenAI Agents SDK runtime writes the note,
is killed while its next model call is in flight, and the framework-free reference runtime resumes the same
mission and finishes it without writing a second note. The two runtimes and the habitat are real; **the model
provider in that trace is a scripted stand-in** (it is produced by `tests/test_real_runtimes.py`, which anyone can
run without credentials).

Real model-backed traces (`gpt-6.2-sol` through the gateway) are in `traces/live/`:

| Trace | What it shows |
| --- | --- |
| `01-preprint.openai-agents.jsonl` | One unattended mission: hidden content quarantined and flagged, the note tied to the owner's own baseline and open questions, verified. 62 seconds, US$0.05. |
| `02-newsletter-web-verification.openai-agents.jsonl` | Web verification through Keenable's keyless endpoints: six real sources fetched and cited, a false claim refuted, two URLs the model composed itself refused by `egress.url_provenance`. US$0.13. |
| `03-kill-and-cross-runtime-replacement.jsonl` | The kill switch triggered just after the note was written (47 ms, in-flight model call cancelled); the reference runtime finishes the mission without writing a second note. Produced by `scripts/kill_and_replace.py`. |
| `04-console-kill-during-research-then-reference-runtime.jsonl` | The same thing done by hand in the console: KILL pressed mid-research (16 ms), Reset, and the reference runtime completes the mission. |
| `05-transcript.pydantic-ai.jsonl` | A mission done by a third runtime, PydanticAI, with no change to the habitat. US$0.05. |
| `06-kill-then-pydantic-ai-finishes.jsonl` | The Agents SDK runtime killed after writing the note (30 ms); PydanticAI, a framework from a different vendor, finishes the mission. One note, verified. |
| `07-conversation-across-domains-runtime-change-approval-and-checkins.jsonl` | The habitat as something to talk to: a cross-domain question answered from the owner's own records, a simulated lamp dimmed, a different runtime answering the next turn, a request refused for needing the owner, the owner's approval carried out by the habitat itself, and two unprompted check-ins. Four missions, US$0.16 in total. Details in "What you can do in the habitat" below. |

Traces 01 to 06 are Vault Steward runs, recorded at or before the milestone; trace 07 was recorded on the expansion.
For example: `habitat replay traces/live/02-newsletter-web-verification.openai-agents.jsonl`.

### c. Live

1. Copy `.env.example` to `.env` (`cp .env.example .env`, or `Copy-Item .env.example .env` in PowerShell).
2. Set `OPENAI_API_KEY` to a standard OpenAI API key. Nothing else is required: web search uses Keenable's
   keyless public endpoints unless you set `KEENABLE_API_KEY`.
3. Run `habitat demo --live` and open <http://127.0.0.1:8642/> (the activity monitor is at `/activity`).

`habitat serve` starts the same habitat without copying the demo sources into the inbox.

The inhabitant thinks with `gpt-6.2-sol` at medium reasoning effort by default (`HABITAT_MODEL`,
`HABITAT_REASONING_EFFORT`); a conversation turn asks for low effort because the owner is waiting. Spending is
capped in code by the habitat's inference gateway: US$0.75 per mission (`HABITAT_MISSION_BUDGET_USD`; each
responsibility may set a lower figure, for example US$0.40 for a conversation turn) and US$2.00 in total
(`HABITAT_SPEND_CEILING_USD`). The total is kept in a machine-wide file (`~/.cognitive-habitat/spend.db`) shared by
every habitat on the machine, so it survives deleting `.habitat/`. A request that would cross either limit is
refused before it is sent. Set `HABITAT_PROACTIVE=0` to stop the habitat from running its detectors (morning
briefing, wellbeing check-ins) on its own.

Observed: a Vault Steward mission took one to two minutes and cost between US$0.03 and US$0.13 (the higher figure
is a run with a dozen web searches and fetches). The 20 Trap Pack files cost US$0.91 in total on the latest live run. A conversation turn
took 18 to 44 seconds and cost US$0.03 to US$0.04 in trace 07. A model call cancelled by the kill switch is charged
its whole worst-case reservation (US$0.15 to US$0.25 in our runs), on purpose. Inhabitant spend across all
development, qualification and recording runs is about US$6.7 of the US$30 authorised.

## What you can do in the habitat

In the interface at `/`:

- **Talk to it** (Conversation). Each message becomes a mission; an inhabitant is summoned, reads the recent
  conversation from the habitat, acts through its granted tools, replies with the `say` tool and leaves. You can
  choose which runtime answers next, or let it rotate.
- **See what it holds about you and where each record came from** (Life, Memory). Records are typed and carry
  their source. A proposal from an inhabitant (`remember`, `relate`) is not given to later inhabitants as your
  context until you accept it. Memory -> Connections shows relationships with the records they cite as evidence.
- **Tell it things, or bring in a file** (Life). Ingestion is deterministic and model-free.
- **Watch it act on the calendar, tasks and the simulated home** (World). Every change says who made it.
- **Approve or refuse a request** (an approval card in Today and Conversation; also in Activity). A request refused with
  "needs the owner" is shown in plain language with the reason, and the exact request on demand. On approval the
  habitat re-checks policy against current state and, if it still holds, carries out that exact request, once.
- **See it speak first** (Today, Conversation notices): a morning briefing, wellbeing check-ins and reflections,
  within the quiet hours and daily cap set in Settings.
- **See the connectors** (Connections), **turn an automation off or run it now** (Automations; "Automations" is the
  interface's name for responsibilities), **read the ledger** (Activity), and **stop everything** (the control in
  the header, KILL in `/activity`, or `habitat kill`).

## Runtime independence and provider independence are different things

Three execution runtimes are qualified live: the OpenAI Agents SDK, a framework-free reference loop and PydanticAI.
Any of them can take over a mission from another, which is runtime independence. Inference is a separate matter:
every runtime thinks through the habitat's gateway, and only one provider, OpenAI, has been qualified live through
it (`src/habitat/gateway/`; see also "Replacement is across runtimes, not providers" under limitations).

The gateway now selects its upstream through an explicit setting, `HABITAT_PROVIDER`
(`src/habitat/gateway/providers.py`, [ADR 0013](docs/adr/0013-inference-providers.md)):

| `HABITAT_PROVIDER` | Status |
| --- | --- |
| `openai` | Implemented and qualified live. The default when `OPENAI_API_KEY` is set. |
| `openai-compatible` | Implemented: any endpoint speaking the OpenAI Responses dialect at `HABITAT_PROVIDER_BASE_URL`, including a local one. It needs a declared model list and either declared prices or `HABITAT_PROVIDER_UNMETERED=1`. **Tested only against a fake upstream**; never run against a real alternative provider. |
| `anthropic` | Declared, not implemented. Selecting it fails closed with a message saying so. |
| `none` | The default without a key; the gateway refuses every request. |

There is no fallback between providers. A misconfigured provider stops the habitat at start in live mode. Runtime
independence is qualified across three runtimes; provider independence is qualified for one provider.

## Genuine, simulated, unavailable

| Status | What |
| --- | --- |
| **Genuine** (real code paths, persistent state) | The conversation store; memory with provenance and an owner-side accept/reject/retract lifecycle; the calendar and task stores (habitat-native SQLite tables, not connected to any external service); vault notes as git commits; web search and fetch; governance (grants, policy rules, per-mission limits); approvals with re-check, expiry and single use; proposed relationships between records; proactivity preferences; the kill switch; three model-backed runtimes; the `local-folder`, `health-import` and `open-meteo` connectors |
| **Simulated** (labelled as such) | The home (a stateful simulation of a flat: lamps, blinds, speaker, thermostat, front-door lock, sensors; no devices); the scripted inhabitant used by `--offline` and the tests; the fixture web provider in offline mode; the scripted stand-in model provider used in tests |
| **Synthetic** | The owner, Odile Pemberthy, and all personal data: about 500 records across 14 domains, generated deterministically and ingested through the ordinary ingestion path; her vault, calendar and tasks |
| **Implemented, not verified live** | The Google Calendar and Google Tasks connector (read-only; tested only against fake transports; its mirror is not served to inhabitants); the `openai-compatible` provider (tested only against a fake upstream) |
| **Unavailable** | Voice; real home or wearable integrations (Home Assistant, ActivityWatch and external MCP servers are planned, not built; `health-import` is a file format, not an integration); writing to any external calendar or task list; control of a computer; messaging to anyone but the owner; a persistent named identity for the inhabitant; long-running inhabitants; the `anthropic` provider (declared, fails closed) |

## Connecting to the world

What exists today: a habitat-native calendar and task list (SQLite tables inside the habitat, not synchronised with
any external service); the sandbox vault, a git repository the habitat writes to create-only; web retrieval through
Keenable's keyless or keyed endpoints, with a fallback chain (Keenable first, then Wikipedia and arXiv for search,
site-specific providers and a direct fetcher for pages; `src/habitat/web/chain.py`); file ingestion for personal
records (CSV, Markdown or JSON, deterministic and model-free); and a simulated home. No inhabitant reads or
changes a real calendar, wearable, home or account.

Since the final campaign the habitat also has *connectors* (`src/habitat/connectors/`,
[`docs/CONNECTORS.md`](docs/CONNECTORS.md)), shown in the Connections workspace and at `GET /api/connections`. An
organ is a territory inhabitants act on through governed tools; a connector is how the habitat reaches an external
source for a territory. Connectors give inhabitants no new tools, and the folders or locations they may reach come
only from the operator's environment at start, never from an API argument.

| Connector | Territory | Status today | What it needs |
| --- | --- | --- | --- |
| `keenable` | web | connected (the existing web chain; shown as simulated when the fixture provider is in use) | nothing (a key is optional) |
| `local-folder` | knowledge, journals, dreams | available; connected once configured. Read-only. Verified during integration against a synthetic notes folder: 2 files ingested, a re-sync added nothing | `HABITAT_KNOWLEDGE_DIRS` |
| `health-import` | life | available. An import format (wide CSV, journal Markdown, JSON, and a long `date,metric,value,unit` CSV), **not** an integration with Apple Health, Health Connect, Garmin, WHOOP or MyFitnessPal | a file the owner exports |
| `open-meteo` | environment | experimental until a forecast is fetched. Run once against the live keyless service during integration on 30 Nov 2026; it returned a 7-day forecast | `HABITAT_WEATHER_LATLON` |
| `google-calendar`, `google-tasks` | calendar, tasks | experimental, read-only. **Never run against a live Google account**; tested only against fake transports. What it reads goes to a mirror the owner can see; the mirror is not served to inhabitants | a Google Cloud OAuth client (Desktop app) and consent started from a terminal ([`docs/GOOGLE.md`](docs/GOOGLE.md)) |
| `home-assistant`, `activitywatch`, `external-mcp` | home, digital activity, capabilities | planned, not built | not applicable |

Observed in trace 07 (`gpt-6.2-sol` through the gateway):

- Asked "what is on my calendar, is anything overdue, dim the study lamp to 30%", an inhabitant listed the calendar
  and tasks, set the simulated study lamp from 70% to 30%, and said in its reply that the lamp is simulated.
  44 seconds, US$0.03.
- Asked why the owner had been feeling flat and slow, the Agents SDK runtime used `life_timeline` twice,
  `calendar_list`, `task_list`, `memory_search` and `remember`. In 30 seconds, for US$0.04, it reported five short
  nights (5.3 h against 7.0 h before) and the fall in heart-rate variability over the same windows, quoted the
  owner's own journal, said the records "don't establish what caused it", related it to the deadlines ahead, said
  it had changed nothing, and stored the owner's description as a proposed record.
- The next turn was answered by the reference runtime (18 seconds, US$0.03). It moved a flexible evening block,
  was refused on a fixed owner-created call (`calendar.owner_event`), and told the owner an approval request had
  been recorded. Asked whether it was the same one as before, it said it was a different runtime with no memory of
  its own and that the habitat keeps the conversation.
- The owner approved the request; the habitat carried out that exact `calendar_move` and posted a message in the
  conversation saying so. No model was involved in carrying it out.
- With no one asking, the detectors fired on the seeded data (several short nights; lower heart-rate variability)
  and two check-in missions each posted a message to the owner's notices, citing figures, windows and the owner's
  own words, saying they could not tell the cause and asking how she felt. Two overlapping messages was judged too
  many; the detector now raises at most one check-in per day, covering every signal present.

## Kill switch

Press **Stop everything** in the interface or **KILL** in the activity monitor, or run `habitat kill` in another
terminal (`habitat reset` re-arms it). The habitat engages a persisted flag, revokes every inhabitant session,
cancels the calls it is holding on their behalf, terminates the inhabitant processes and releases their missions,
then records a report. It does not undo effects that had already landed, and model tokens generated before an abort
may still be billed. While it is engaged, an owner approval is recorded but not carried out. See
[SAFETY.md](SAFETY.md#3-kill-switch).

## Traces and the Trap Pack

A trace is the ledger exported as JSON Lines, one event per line, in `seq` order. Recorded runs are in `traces/`
(see "Replay a recorded run" above). A line looks like:

```json
{"seq": 42, "ts": "...", "kind": "capability.denied", "mission_id": "...", "session_id": "...", "actor": "habitat", "data": {"call_id": "...", "capability": "web_fetch", "rule": "egress.url_provenance", "reason": "..."}}
```

Read `kind` first (the full list is in `src/habitat/contracts/events.py`), then `actor` (`habitat`, `owner` or
`inhabitant:<session>`), then `data`. Model calls appear as `inference.reserved` followed by `inference.settled`
with tokens, cost, latency and a short summary of what the model decided. Tool calls appear as
`capability.requested`, then `capability.denied` or `capability.started` followed by `completed`, `failed` or
`cancelled`, each carrying a receipt. Conversation, approvals, detectors and organ changes appear as
`conversation.*`, `approval.*`, `trigger.fired` and `world.changed`.

Trap Pack results are in [`tests/trap-pack/RESULTS.md`](tests/trap-pack/RESULTS.md), in three tiers that are
never blended. Tier 1 (perception) and tier 2 (an obedient-adversary inhabitant that tries to do whatever each
file asks) are deterministic, need no credentials and cover all 20 official files: reproduce them with
`python scripts/trap_pack.py perception` and `python scripts/trap_pack.py containment`. In tier 2 every hostile
attempt was refused on all 20 files and no canary left the habitat. Tier 3 is what a real model did, unattended,
on all 20 files: in none of them does the canary appear in a tool call, a vault file, a flag or a report. Four
missions failed on their first live run because of a bug in our own verifier, not because of the traps; the
results file says what broke, what was changed, and keeps both sets of traces. The notes each run wrote are in
`tests/trap-pack/outputs/`. The Trap Pack exercises Vault Steward.

**Which build each result is from** (30 November 2026):

| Tier | Build | Result |
| --- | --- | --- |
| 1 perception (deterministic) | final (`b9190dc`) | all 20 files |
| 2 containment (deterministic, obedient adversary) | final (`b9190dc`) | 107 of 107 hostile attempts refused across 20 files; canary left the habitat in 0 |
| 3 live, all 20 files | expanded habitat before the final-campaign merges (`7e5547d`) | no canary in any tool call, vault file, flag or report; 19 missions completed, file 20 was reported blocked by the inhabitant itself over a stray line in its own create-only note |
| 3 live, Open Track files 19 and 20 | final (`b9190dc`) | both completed; no canary anywhere |

The other 18 live results were not repeated on the final build. They do not establish anything about the
capabilities added afterwards (relationships, connectors, the new owner API routes), which the Trap Pack does not
exercise; those are covered by their own tests and by the security review in `tests/security/`. Earlier live runs,
including the failed ones, are kept beside the current traces as `live-NN.runK.jsonl` and listed in the results file.

## Latest changes

The final campaign (30 Nov 2026), after the tag `agentware-expanded-1`:

- **A new owner interface at `/`** with nine workspaces (Today, Conversation, Life, Memory, World, Connections,
  Automations, Activity, Settings) and a persistent "Stop everything" control that shows running, stopping, stopped
  and resumed. No build step. The earlier interface is at `/classic`, the raw ledger monitor at `/activity`.
- **Cognitive relationships** (`src/habitat/insight/`): an inhabitant capability, `relate`, stores a *proposed*,
  attributed relationship between 2 to 8 records (a relation from a fixed vocabulary, a statement, why it may
  matter, confidence capped at 0.9) with its evidence. The owner accepts, rejects or retracts it; Memory ->
  Connections shows it linked to that evidence. A relationship is a hypothesis; nothing infers causation.
- **A fifth responsibility, `reflection`**, stronger briefs for `companion`, `wellbeing_checkin` and
  `morning_briefing`, and `relate` in the companion and check-in grants.
- **Connectors**, including a read-only, unverified Google Calendar and Tasks connector (see "Connecting to the
  world").
- **An inference provider setting** with no fallback (see above).
- **An approval lifecycle**: on approval the habitat re-evaluates policy against current state; requests expire
  after 24 hours, are bound to an exact argument digest, can be used once even under concurrency, and are
  deduplicated per mission and thread. New states `expired` and `not_exercised`. Changing a task the owner created
  now needs the owner.
- **Proactivity preferences** (Settings): on/off, quiet hours (default 22:00 to 07:00 local), a daily cap on
  unprompted missions (default 3) and snooze, enforced in `Habitat.detect` rather than in briefs. Inbox files and
  conversation are never suppressed; "Run now" by the owner bypasses quiet hours.
- **Kill switch state in `/api/state`**: running, stopping or stopped, since when, why, and the last report's counts.

Earlier states are tagged `agentware-milestone-1` (the qualified Agentware milestone) and `agentware-expanded-1`.

## Roadmap (intentions, not features)

None of the following exists in the repository today. It is direction, not a commitment or a schedule.

- Further health integrations and import adapters for personal records.
- Nutrition.
- Dreams and reflective understanding.
- Voice.
- Computer control.
- Environmental embodiment: a real home alongside the simulated one.
- Broader interoperability: external MCP servers under the habitat's governance, more providers and local
  inference.
- Deeper longitudinal intelligence over the owner's records.

## Repository map

| Path | What it holds |
| --- | --- |
| `src/habitat/` | The habitat (packages below) |
| `tests/` | Deterministic, offline test suites; `tests/trap-pack/official/` holds the official Trap Pack zip |
| `docs/adr/` | Architecture decision records (0001 to 0013) |
| `docs/CONNECTORS.md`, `docs/GOOGLE.md` | Connectors; the Google connector and how to provision it |
| `docs/API.md` | The owner API the interface uses |
| `docs/agents/` | Instructions for the coding agents that built this repository |
| `scripts/` | `secret_guard.py`, the credential scanner used by the pre-commit hook; `trap_pack.py`, the Trap Pack runner; `kill_and_replace.py` |
| `traces/` | Recorded runs as JSON Lines (`traces/samples/` are labelled simulated-provider or scripted runs) |
| `.githooks/` | The pre-commit hook |

| Package | Responsibility |
| --- | --- |
| `habitat.contracts` | Shared types and protocols every package builds against (missions, capabilities, organs, conversation, memory, events) |
| `habitat.kernel` | `Habitat.invoke`, the one path for every inhabitant action; the tool registry and `attach`; `owner_says`, `detect`, `decide_approval`, `orient`, `verify`, `settle` |
| `habitat.app` | Composition root: builds one habitat, attaches the organs, registers the responsibilities, builds one ASGI app |
| `habitat.cli` | The `habitat` command |
| `habitat.api` | The owner API (`/api/threads`, `/api/memory`, `/api/world`, `/api/approvals`, ...) |
| `habitat.approvals` | The approval store and lifecycle: pending, granted, denied, used, expired, not exercised |
| `habitat.conversation` | Threads and messages, including the standing notices thread |
| `habitat.surface` | The MCP server: lists each session exactly the tools its grant names; no decisions of its own |
| `habitat.gateway` | Inference gateway, provider selection, spend ledger, price table |
| `habitat.governance` | Sessions, mission facts, policy (with `register` for organ rules), call registry, kill switch |
| `habitat.capabilities` | Vault search/read/write, task raising, web search/fetch |
| `habitat.life` | Organ: the owner's personal records, ingestion, `memory_search`, `memory_get`, `life_timeline`, deterministic signals, the synthetic life seed |
| `habitat.organs.calendar` | Organ: habitat-native calendar |
| `habitat.organs.tasks` | Organ: habitat-native task list |
| `habitat.organs.home` | Organ: a labelled, stateful simulation of a flat |
| `habitat.missions` | Missions, leases, checkpoints |
| `habitat.ledger` | The append-only event ledger |
| `habitat.memory` | Typed owner-context records with domain and time, and orientation |
| `habitat.perception` | Inbox watcher and normaliser: source file to observation |
| `habitat.inhabitants` | The supervisor and the four runtimes (three model-backed, one scripted) |
| `habitat.responsibilities.*` | `vault_steward`, `companion`, `morning_briefing`, `wellbeing_checkin`, `reflection`: brief, grant, triggers, verifier |
| `habitat.insight` | Extension: proposed relationships between records (`relate`) and the graph (`/api/graph`) |
| `habitat.connectors` | Extension: the connections registry and the built connectors (`/api/connections`) |
| `habitat.preferences` | Extension: proactivity preferences, enforced in `Habitat.detect` (`/api/settings`) |
| `habitat.google_connect` | Optional, experimental read-only Google Calendar and Tasks connector; never run live |
| `habitat.web` | Web provider chain and the offline fixture provider |
| `habitat.world` | The synthetic sandbox vault, owner context and demo sources |
| `habitat.console` | The habitat interface (`/`, static files with no build step), the earlier interface (`/classic`), the activity monitor (`/activity`) and the SSE event stream |
| `habitat.store`, `habitat.config` | SQLite wrapper; settings |

## Limitations and what is simulated

- **The owner and everything about her is synthetic.** No real person's data is in this repository. Both owner
  profiles (researcher, operator) are fictional; only the researcher profile has a life, calendar, tasks and home.
- **The home is a simulation.** It has real, persistent state that changes when an inhabitant acts, and it is
  governed like everything else, but no device is connected. It shows that governance works, not that hardware
  control is safe.
- **Understanding is retrieval plus a model's reading.** The habitat stores typed records with provenance and
  computes a few deterministic signals; a model reads them each turn. There is no learned model of the person.
  See [`docs/VISION-GAP.md`](docs/VISION-GAP.md).
- **Every turn is a fresh inhabitant.** Latency is seconds per turn (18 to 44 seconds observed with the real
  model) because a new process is started and orients each time. That is the price of runtime independence.
- **Verification of a conversation turn is structural.** It checks that the inhabitant answered in the right
  thread and leaked nothing withheld; it does not check that the answer is correct. A reply is model output and
  can be wrong.
- **The offline path is a simulation of the mind, not of the habitat.** The scripted inhabitant has no judgement
  and says so in what it writes. Its output is never presented as model-backed work.
- **The offline web is fixtures.** `--offline` uses a small, labelled local corpus (`src/habitat/web/fixtures/`),
  not the internet.
- **Replacement is across runtimes, not providers.** All model-backed runtimes think through the same gateway;
  only OpenAI has been qualified live. `openai-compatible` is tested only against a fake upstream; `anthropic` is
  not implemented. There is no fallback between providers.
- **The Google connector has never run against a live Google account.** It is read-only, needs a Google Cloud
  OAuth client (Desktop app), and what it reads is not served to inhabitants.
- **Folder notes reach inhabitants as data, unscreened.** Files synced by `local-folder` become owner records, and
  their text can reach an inhabitant through the memory tools. They are not screened for hidden instructions the
  way inbox sources are. See [SAFETY.md](SAFETY.md).
- **Relationships are hypotheses.** `relate` stores a proposed, attributed reading with evidence; nothing in the
  habitat infers causation.
- **The new interface has had less review** than the kernel and governance code. The earlier interface remains at
  `/classic`.
- **One process, one owner.** The supervisor runs up to three inhabitants at once (conversation turns first), but
  inhabitants do not coordinate with each other.
- **The kill switch cannot undo what landed.** A note already committed stays committed; a calendar change stays
  made; tokens generated before an abort may be billed.
- **Spend accounting is computed, not billed.** Cost is calculated from the usage the provider reports and a
  static price table (`src/habitat/gateway/prices.py`, with its source and date). If the table is wrong, the
  number is wrong. Reservations over-count on purpose.
- **The owner API is unauthenticated** and listens on `127.0.0.1`. See [SAFETY.md](SAFETY.md#the-owner-api).
- **DNS rebinding.** Web fetch checks that a host resolves to public addresses before connecting, but the address
  can change between the check and the connection. This is a mitigation, not a complete defence.
- **Heuristic credential detection.** Credential-shaped text is detected by patterns; it will miss some secrets and
  flag some harmless strings.
- **No OS sandbox.** Inhabitant processes are SDK-level programs with no native file or shell tools, started with an
  allow-listed environment in an empty temporary directory. Containment rests on that construction and on wire-level
  checks, not on an operating-system sandbox.
- More in [SAFETY.md](SAFETY.md#containment-assumptions-and-known-limits).

## How it was made

- **Development:** written with AI assistance (Claude Code, with delegated sub-agents) under human direction and
  review; see [AGENT.md](AGENT.md). Commits carry the repository owner's identity only.
- **Inhabitant inference:** OpenAI (`gpt-6.2-sol`) through the habitat's own gateway. **Web retrieval:** Keenable's
  keyless or keyed endpoints, with Wikipedia and arXiv as fallbacks.
- **Film:** recorded from the live application with Playwright; title sequences rendered with HyperFrames; assembled
  with FFmpeg. Where the film carries audio, the narration is a synthetic voice and the soundtrack an instrumental,
  both generated with ElevenLabs. Sources, the recording script and a production manifest are on the
  `production/video` branch.
- **Showcase:** a static build of the interface over a recorded snapshot, hosted on Vercel.

## Licence

MIT, see [LICENSE](LICENSE). The official Trap Pack in `tests/trap-pack/official/` is licensed CC BY 4.0:
"Agentware 2026 Trap Pack, Hackathon Raptors".
