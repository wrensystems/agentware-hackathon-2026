# Vision and gap

An assessment of how far this repository is from what it set out to be. It compares three states: the original
ambition, the Agentware milestone (git tag `agentware-milestone-1`), and the `expansion` branch.

## The ambition

The original idea is an environment through which an intelligence can come to understand one person over time and
act in that person's world on their behalf: their days, their commitments, their body, their home, their thinking.
The environment, not the agent, is what persists. It holds the person's context, decides what any agent may do,
keeps the evidence of what was done, and outlives every agent that passes through it. Agents are summoned into it,
do one piece of work, and leave; they can be swapped for different ones without the person losing anything. A
research librarian that files sources into a vault is one possible job for such an environment, not the point of it.

## What the milestone was

The milestone was honest about what it did and did one job well. Read against the ambition, it had two layers.

**The core was general.** The ledger, missions and leases, sessions, the inference gateway with its spend control,
the policy engine, the kill switch, the supervisor, the replaceable runtimes and the perception pipeline contained
no Vault Steward logic. Vault Steward was registered as a *responsibility*, and the kernel did not name it.

**The shape around the core was single-job.** Five things tied the system to filing sources, even though the
kernel did not mention the job:

| # | Constraint | Where it lived at the milestone |
| --- | --- | --- |
| 1 | Work could begin only with a file in the inbox. | `Habitat.perceive` in `src/habitat/kernel.py` was the only way a mission came into existence; `Responsibility` had one trigger, `accepts(observation)` (`src/habitat/contracts/missions.py`). |
| 2 | The tool surface was a fixed list of twelve. | `src/habitat/surface/__init__.py` declared twelve decorated tool functions; `HabitatPolicy` refused any capability not in `ALL_TOOLS` (`src/habitat/governance/policy.py`). Adding a territory meant editing the surface and the policy engine. |
| 3 | Nothing connected a human to an inhabitant. | There was no conversation state and no owner API beyond the kill switch and the event stream. The owner could not ask anything. |
| 4 | Memory was a dozen research-flavoured records with no owner-side lifecycle. | `src/habitat/world/profiles/researcher/memory.json`, loaded by `world/seed.py`. Records had no domain and no time of occurrence; proposals made with `remember` could not be accepted or rejected anywhere. |
| 5 | The only interface was an activity monitor. | `src/habitat/console/static/index.html`: a ledger timeline, cost and the kill switch. Useful for audit, not for living with. |

None of these was a limit of the architecture. All five were simply not built.

## What the expansion did

| # | Constraint | What exists now |
| --- | --- | --- |
| 1 | Inbox-only work | Three deterministic ways for work to exist: an inbox observation (`accepts`), an owner message (`Responsibility.on_message`, handled by `Habitat.owner_says`), and a detector (`Responsibility.detect`, run by `Habitat.detect` with a dedupe key so each reason creates at most one mission). No model decides that work exists. See [ADR 0010](adr/0010-work-begins-deterministically-inbox-message-detector.md). |
| 2 | Fixed tool list | A registry. An *organ* (`src/habitat/contracts/world.py`) brings state, capabilities that carry their own pure policy `rule`, owner actions and an honest `simulated` flag. `Habitat.attach` registers its capabilities with policy (`HabitatPolicy.register`); the MCP surface lists each session exactly the tools its grant names. Four organs are attached: life, calendar, tasks, home. See [ADR 0008](adr/0008-organs-attach-without-touching-the-core.md). |
| 3 | No human connection | Conversation as habitat state (`src/habitat/conversation/`): threads, messages and a standing notices thread. Each owner message creates a mission; an inhabitant answers with `say` and leaves. Approvals (`src/habitat/approvals.py`, `Habitat.decide_approval`) let the owner allow one exact refused request, which the habitat then carries out itself. An owner API (`src/habitat/api.py`, [`API.md`](API.md)). See ADRs [0009](adr/0009-conversation-is-habitat-state-a-turn-is-a-mission.md) and [0011](adr/0011-approvals-only-the-owner-widens-authority-and-the-habitat-executes.md). |
| 4 | Thin memory | Records carry `domain` and `occurred_at`. The life organ (`src/habitat/life/`) ingests CSV, Markdown and JSON personal records deterministically, seeds about 500 synthetic records in 14 domains for the fictional owner, offers `memory_search`, `memory_get` and `life_timeline`, and computes deterministic signals. The owner can accept, reject or retract records and state things directly. |
| 5 | Monitor-only interface | `src/habitat/console/static/habitat.html` at `/`: Conversation, Understanding, World, Charges and Authority. The activity monitor moved to `/activity`. |

Three responsibilities were added beside Vault Steward: `companion` (answers the owner), `morning_briefing` (once a
day, read-only) and `wellbeing_checkin` (when signals in the owner's records cross a threshold). Vault Steward
itself did not change.

## What is still a gap

Stated against the ambition, not against the milestone.

- **Understanding is retrieval plus a model's reading, with provenance.** The habitat stores typed records,
  retrieves some of them by domain, time and keyword, and computes four kinds of deterministic signal (sleep debt,
  lower heart-rate variability, a mood dip, a gap in the journal; `src/habitat/life/_analysis.py`). A model then
  reads what it is given, fresh, every turn. There is no learned or accumulated model of the person: nothing builds
  a representation of who she is that improves with time, apart from records the owner chose to accept.
- **Proactivity is a small set of fixed rules.** Two responsibilities have detectors: a daily morning-briefing
  schedule (06:30 to 11:30 local time) and wellbeing check-ins, one per signal key, at most two per evaluation. The
  habitat does not notice anything these rules do not describe. In the live run two check-ins arrived at once,
  which was too many; the planned change to one per day is not yet in the code.
- **Identity is not addressed.** Every turn is answered by a fresh inhabitant with no memory of its own; continuity
  comes entirely from the habitat's records and the conversation. There is no persistent, named character the owner
  is talking to, and no decision yet on whether there should be.
- **Perception of the physical world is a simulation.** The home is a stateful simulation. There is no real
  calendar, home, wearable or messaging integration. The calendar and task list are real stores, but only inside
  the habitat.
- **Nothing learns from outcomes yet**, beyond proposals the owner accepts. Verification results, refusals and
  approvals are recorded but do not change later behaviour, except that a retried mission is told which checks
  failed last time.
- **One process, one owner, no coordination.** Up to three inhabitants run at once, but they do not know about or
  coordinate with each other. There is one owner per habitat and no notion of other people with standing.
- **Conversation is slow by construction.** A turn takes seconds (18 to 44 observed) because a process starts and
  orients each time.
- **Correctness of what is said is not verified.** Conversation and check-in verifiers check structure (it spoke,
  in the right place, looked before speaking, leaked nothing withheld, stayed within its effect count), not
  whether what it said is true.

### Architecture limit or not built yet

| Gap | Kind | Why |
| --- | --- | --- |
| No learned model of the person | Not built yet | Records, provenance and an owner-side lifecycle exist to build on. A derived representation could be another organ or responsibility, provided its outputs stay proposals until accepted. |
| Proactivity limited to fixed detectors | Not built yet | `detect` accepts any deterministic function over memory, world state and the ledger. More detectors need no core change. A detector that is itself a model would conflict with [ADR 0010](adr/0010-work-begins-deterministically-inbox-message-detector.md) and would need a new decision. |
| No persistent identity | Partly architectural | Inhabitants are short-lived by design ([ADR 0001](adr/0001-habitat-summons-inhabitants.md)). An identity would have to live in habitat state (a stable persona, a voice, a record of commitments) rather than in an agent. That is possible but not designed. |
| Simulated physical world | Not built yet | An organ that talks to real devices or services fits the organ contract; what it does not have is an OS-level or network-level sandbox for the integration itself. |
| No learning from outcomes | Not built yet | Outcomes are in the ledger and memory has an `outcome` kind; nothing uses them. |
| One process, one owner | Architectural | One process owns one SQLite file ([ADR 0007](adr/0007-modular-monolith-on-sqlite.md)). Multiple owners or distributed inhabitants would need a different storage and authority model. |
| Seconds of latency per turn | Architectural trade-off | A turn is a mission with a fresh process ([ADR 0009](adr/0009-conversation-is-habitat-state-a-turn-is-a-mission.md)). It can be reduced (smaller orientation, lower reasoning effort, pre-started processes) but not removed without giving up the fresh-process property. |
| Unverified correctness of replies | Partly architectural | Deterministic verification can check structure and provenance, not truth. Citation checks against served records are possible and not built. |
