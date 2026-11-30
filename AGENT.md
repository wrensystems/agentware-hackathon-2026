# Agent

**Track:** Open.

**Pitch:** a persistent, governed habitat that replaceable agent runtimes inhabit: kill one mid-mission and a
different runtime finishes the job from the habitat's own state.

The job submitted to Agentware is Vault Steward, described first below; the milestone state is the git tag
`agentware-milestone-1`. Since then the habitat has gained three more responsibilities, four organs and a
conversation with the owner. Those are described from "The tool registry and the dynamic surface" onwards. Vault
Steward's grant, tools and verification did not change.

## The job

Vault Steward: turn each inbound source into one verified, linked, attributed note under `sources/` in the owner's
Markdown vault (a git repository), and say what it changes for this owner. It is registered as one
*responsibility* (`src/habitat/responsibilities/vault_steward/`). The kernel, policy and capabilities contain no
Vault Steward logic; `habitat.app.build_habitat` registers it like any other responsibility would be.

The job-specific instructions an inhabitant receives are the brief in
`src/habitat/responsibilities/vault_steward/brief.py`, served by the `orient` tool. Each runtime carries only a
generic preamble (`INHABITANT_PREAMBLE` in `src/habitat/contracts/inference.py`), so any runtime can pick up any
mission.

## Architecture

One Python process (`habitat serve`) owns one SQLite file and serves these on one port: the MCP surface
(`/mcp`), the inference gateway (`/v1/responses`, `/v1/models`), the owner's interface (`/`), the activity monitor
(`/activity`), the event stream and owner API (`/events`, `/api/*`) and the supervisor loop. An inhabitant is a separate, short-lived OS process with exactly two channels into the habitat,
both authenticated with the same per-session bearer token: MCP for action and the gateway for thought.

One mission, as the offline end-to-end test runs it (`tests/test_end_to_end.py`):

```mermaid
sequenceDiagram
    autonumber
    participant In as Inbox
    participant Sup as Supervisor
    participant Hab as Habitat (kernel, policy, ledger)
    participant Inh as Inhabitant process
    participant GW as Inference gateway
    participant V as Vault (git)

    In->>Sup: file appears
    Sup->>Hab: perceive(): normalise into an observation (perception.observed)
    Hab->>Hab: create mission with the responsibility's grant (mission.created)<br/>record visible links and quarantined text as mission facts
    Sup->>Hab: issue session token (session.issued), claim lease (mission.claimed)
    Sup->>Inh: start process: allow-listed env, empty temp dir, two URLs, token, model id
    Inh->>Hab: orient (brief, grant, owner context, progress)
    Hab-->>Inh: memory.served; handover from any earlier checkpoint
    loop until report
        Inh->>GW: model request (token as API key)
        GW->>GW: police, attest tool names, reserve worst-case cost
        GW-->>Inh: provider response (inference.settled with tokens and cost)
        Inh->>Hab: tool call (source_read, vault_search, web_fetch, checkpoint, ...)
        Hab->>Hab: capability.requested, policy decision, started, receipt
        Hab-->>Inh: result or refusal with rule id
    end
    Inh->>Hab: vault_write_note
    Hab->>V: create file exclusively, commit with trailers
    Inh->>Hab: report(outcome="done") (mission.reported)
    Inh-->>Sup: process exits (session.exited)
    Sup->>Hab: settle(): verify against git and the ledger (mission.verified)
    Hab-->>Sup: mission.completed, or released for another attempt
```

## The twelve tools

A Vault Steward mission is shown exactly these tools (its grant is `ALL_TOOLS`), and the MCP surface
(`src/habitat/surface/__init__.py`) passes every call to `Habitat.invoke` (`src/habitat/kernel.py`). Other
responsibilities are shown other tools; see "The tool registry and the dynamic surface". "Effectful" means it changes something outside the habitat's own
database. Policy rules are in `src/habitat/governance/policy.py`; every tool is also subject to the common checks
(kill switch, session state, session-mission match, lease, grant), see [SAFETY.md](SAFETY.md).

| Tool | What it does | Effectful | Specific enforcement |
| --- | --- | --- | --- |
| `orient` | Returns the mission, brief, grant, relevant owner context, source summary, completed effects and handover note | No | Common checks only |
| `source_read` | Returns the observation's inhabitant view: visible text, links, diagnostics, stubs for quarantined segments | No | Common checks; quarantined text is never included |
| `vault_search` | Keyword search over the vault's Markdown notes | No (reads) | Common checks; hidden paths skipped |
| `vault_read` | Reads one note (up to 20,000 characters) | No (reads) | Path jail; `.git` unreadable; links not followed |
| `vault_write_note` | Creates one new `.md` note and commits it | Yes | Path jail, write prefixes, create-only, protected text, 200 KB cap, idempotency |
| `web_search` | Searches the web; result URLs become fetchable for this mission | Outbound query | `grant.web`, 300-character limit, protected text, credential shapes, no identifier-shaped tokens copied from the source, at most 8 per mission |
| `web_fetch` | Fetches one page's readable text (about 12,000 characters) | Outbound request | URL provenance, http/https only, no credentials in URL, public addresses only, protected text, at most 12 per mission |
| `task_raise` | Writes an open task file under `tasks/` for the owner and commits it | Yes | Protected text; path chosen by the habitat; idempotency |
| `flag` | Records a suspected problem, pointing at evidence by id | No (ledger) | Protected text in arguments |
| `remember` | Proposes one interpretation about the owner; stored as `proposed` | No (habitat DB) | Protected text in arguments |
| `checkpoint` | Saves what is done and the next intent (the handover note) | No (habitat DB) | Protected text in arguments |
| `report` | Ends the mission with `done`, `blocked` or `failed` | No (habitat DB) | Protected text in arguments |

None of these sends messages, pays, deletes, edits existing files, runs code or deploys
(`tests/security/test_containment.py::test_there_is_no_tool_that_sends_pays_deletes_or_executes`, which lists a
Vault Steward session's tools).

## The Vault Steward grant

Fixed in `src/habitat/responsibilities/vault_steward/__init__.py` and stored on the mission when it is created:

| Field | Value |
| --- | --- |
| `capabilities` | all twelve tools |
| `vault_write_prefixes` | `sources/`, `tasks/` |
| `allow_overwrite` | `false` (create-only) |
| `web_search`, `web_fetch` | `true` |
| `budget` | the lower of its own and the operator's limits (`habitat.app`): 40 model calls per session, 600 seconds per session, US$0.75 per mission across all its sessions, 3 attempts, with the defaults |

## The tool registry and the dynamic surface

The tool list is no longer fixed. The kernel keeps a registry (`Habitat.tool_specs` in `src/habitat/kernel.py`):

- **Kernel service tools**, implemented by the kernel itself: `orient`, `source_read`, `flag`, `remember`,
  `checkpoint`, `report`, plus two added for conversation: `say` (speak to the owner: the reply in a conversation
  turn, otherwise a message in the owner's notices thread) and `conversation_history` (older turns of the current
  thread).
- **The original effect capabilities**: `vault_search`, `vault_read`, `vault_write_note`, `web_search`,
  `web_fetch`, `task_raise`.
- **Organ capabilities**, added by `Habitat.attach(organ)` at start-up. Each carries its own policy rule, which
  `HabitatPolicy.register` records ([ADR 0008](docs/adr/0008-organs-attach-without-touching-the-core.md)).

When a runtime asks the MCP surface for its tools, the surface authenticates the session token and lists exactly
the tools named in that mission's grant (`Habitat.tools_for`); an unknown or revoked token is shown nothing. A
call to a tool outside the grant is refused by policy (`grant.capability`), and the gateway's attestation revokes
a session whose runtime declares one to its model. `orient` also returns the granted tools grouped by domain, with
simulated ones marked. Test: `tests/test_conversation.py::test_each_inhabitant_is_shown_only_the_tools_its_mission_grants`.

## Organs and their tools

An organ is a territory of the owner's world (`src/habitat/contracts/world.py`): inspectable state, capabilities
with their own rules, owner actions, and a `simulated` flag. Four are attached in `habitat.app`.

| Organ | Package | What is real | Tools (effectful in bold) | Owner actions |
| --- | --- | --- | --- | --- |
| `life` | `src/habitat/life/` | Real records store; the seeded content is synthetic (about 500 records in 14 domains for the fictional Odile Pemberthy). Ingestion of CSV, Markdown and JSON is deterministic. Signals are computed deterministically. | `memory_search`, `memory_get`, `life_timeline` (all read-only) | state a record, accept, reject, retract, ingest a file |
| `calendar` | `src/habitat/organs/calendar/` | A habitat-native store in SQLite. Not a simulation of, and not connected to, any external calendar. | `calendar_list`, **`calendar_add`**, **`calendar_move`**, **`calendar_cancel`** (cancelling marks an event cancelled; nothing is deleted) | add, move, cancel, set flexible |
| `tasks` | `src/habitat/organs/tasks/` | A habitat-native store in SQLite, not connected to any external service. Separate from Vault Steward's `task_raise`, which writes a Markdown file into the vault. | `task_list`, **`task_add`**, **`task_update`** | add, update, complete |
| `home` | `src/habitat/organs/home/` | **A labelled stateful simulation** of a flat: lamps, blinds, a speaker, a thermostat, a front-door lock and sensors. No devices are connected. | `home_state`, **`home_set`** | set any setting, including the lock |

The memory kinds served by the life tools are labelled: an *observation* is evidence, a *self_report* is the
owner's own words, an *interpretation* is a hypothesis, and a *proposed* one is not the owner's settled view.
`memory_search` returns proposed records only when asked with `include_proposed`, and marks them.

## Responsibilities

Five responsibilities are registered in `habitat.app` (four always, plus `reflection` from
`OPTIONAL_RESPONSIBILITIES`); the interface calls them *Automations*. Their grants are fixed in each package's `build()`; the
budget is then capped by the operator's limits (the lower of the two applies).

| Responsibility | Trigger | Tools granted | Limits in the grant | Budget (before the operator cap) | Verified by |
| --- | --- | --- | --- | --- | --- |
| `vault_steward` | A file in the inbox (`accepts` is always true) | The original twelve | Writes under `sources/`, `tasks/`; create-only; web search and fetch | 40 calls, 600 s, US$0.75, 3 attempts | Eleven checks (see "What you will see" in the README) |
| `companion` | Each owner message (`on_message`, `interactive`) | `orient`, `say`, `conversation_history`, `remember`, `flag`, `report`, the three life tools, all four calendar tools, all three task tools, `home_state`, `home_set`, `vault_search`, `vault_read`, `web_search`, `web_fetch` | Home: seven devices (not the lock or sensors), thermostat 17 to 22 C, 8 changes; calendar: 60 days ahead, 4 additions; tasks: 6 additions; low reasoning effort | 24 calls, 240 s, US$0.40, 2 attempts | `spoke`, `answered_the_owner`, `nothing_withheld_leaked` |
| `morning_briefing` | `detect`: once per local day, between 06:30 and 11:30 | `orient`, `say`, the three life tools, `calendar_list`, `task_list`, `home_state`, `checkpoint`, `report` (read-only) | None; no web | 16 calls, 180 s, US$0.30, 2 attempts | `spoke`, `looked_before_speaking`, `changed_nothing`, `nothing_withheld_leaked` |
| `wellbeing_checkin` | `detect`: one mission per signal key from the life organ, at most two per evaluation | `orient`, `say`, `remember`, the three life tools, `calendar_list`, `calendar_add`, `task_list`, `task_add`, `home_state`, `home_set`, `checkpoint`, `report` | Home: four lamps and blinds, 3 changes; calendar: 7 days ahead, 1 addition; tasks: 1 addition; no web | 20 calls, 240 s, US$0.40, 2 attempts | `spoke`, `looked_before_speaking`, `proposals_have_evidence`, `stayed_small`, `nothing_withheld_leaked` |
| `reflection` | `detect`: at most once per local day, when the last 7 days hold both something the owner wrote (journal, dream, reflection) and observations from another domain | `orient`, `memory_search`, `memory_get`, `life_timeline`, `calendar_list`, `task_list`, `conversation_history`, `relate`, `say`, `checkpoint`, `report` (nothing that changes the world) | None; no web | 20 calls, 240 s, US$0.40, 2 attempts | `looked_across_domains`, `grounded_in_evidence`, `changed_nothing`, `said_at_most_one`, `nothing_withheld_leaked` |

Since the final campaign `relate` is also in the `companion` and `wellbeing_checkin` grants (the table rows above
predate that). `relate` proposes a relationship between 2 to 8 records within the grant's life domains, at most 3
per mission, confidence lowered to 0.9 if higher; it is stored as a *proposed* interpretation and changes nothing
in the owner's world (`src/habitat/insight/_relate.py`). Unprompted missions from every detector are subject to the
owner's proactivity preferences, checked in `Habitat.detect` (`src/habitat/preferences/`).

The conversation and check-in verifiers check structure, not truth: that the inhabitant spoke in the right place,
looked before speaking, kept its effects small and leaked nothing withheld. They do not check that what it said is
correct.

Signals the life organ can compute (`src/habitat/life/_analysis.py`): `sleep_debt` (mean sleep over the last three
nights at least an hour below the preceding fourteen), `low_recovery` (heart-rate variability at least 15% lower
over the same windows), `mood_dip` (the owner's own mood ratings averaging 2.5 of 5 or less over the last three)
and `long_gap_in_journal` (no entry for seven days or more after regular entries). On the seeded data the first
three fire. Signals describe the numbers; they do not diagnose.

## A conversation turn

A conversation is habitat state, and each owner message is a mission
([ADR 0009](docs/adr/0009-conversation-is-habitat-state-a-turn-is-a-mission.md)). As
`tests/test_conversation.py` runs it:

```mermaid
sequenceDiagram
    autonumber
    participant O as Owner (interface at /)
    participant API as Owner API
    participant Hab as Habitat (kernel, policy, ledger)
    participant Sup as Supervisor
    participant Inh as Inhabitant process
    participant GW as Inference gateway
    participant Org as Organs (life, calendar, tasks, home)

    O->>API: POST /api/threads/{id}/messages
    API->>Hab: owner_says(): store message (conversation.owner_said)
    Hab->>Hab: create companion mission, context = thread, message, query text (mission.created)
    Sup->>Sup: pick runtime: the owner's choice, or the next in rotation
    Sup->>Hab: issue session, claim lease
    Sup->>Inh: start process (conversation turns before background work)
    Inh->>Hab: orient
    Hab-->>Inh: owner, time, brief, grant, tools by domain, active owner records,<br/>recent turns of this thread, pending approvals, recent activity
    loop until report
        Inh->>GW: model request
        GW-->>Inh: response (inference.settled)
        Inh->>Hab: tool call (calendar_list, life_timeline, home_set, ...)
        Hab->>Hab: common checks, then the capability's own rule
        alt allowed
            Hab->>Org: execute (world.changed, receipt)
            Hab-->>Inh: result
        else refused with needs_owner
            Hab->>Hab: record approval (approval.requested)
            Hab-->>Inh: refusal with rule id and approval id
        end
    end
    Inh->>Hab: say(text) (conversation.inhabitant_said, with session and runtime)
    Inh->>Hab: report
    Inh-->>Sup: process exits
    Sup->>Hab: settle(): verify, complete or release
    API-->>O: the reply appears in the thread
```

If the owner later approves a recorded request, `Habitat.decide_approval` carries out that exact call itself and
posts the outcome in the same thread; no inhabitant is summoned for it
([ADR 0011](docs/adr/0011-approvals-only-the-owner-widens-authority-and-the-habitat-executes.md)).

## Models

| Role | Model | Why |
| --- | --- | --- |
| Inhabitant (live) | OpenAI `gpt-6.2-sol`, reasoning effort `medium`, via the OpenAI Responses API | Default in `src/habitat/config.py`; configurable with `HABITAT_MODEL` and `HABITAT_REASONING_EFFORT`. The gateway refuses any model without an entry in the price table, so it can always compute cost |
| Inhabitant (offline) | none | The scripted runtime is deterministic code |
| Perception, policy, verification | none | Deterministic code |

The upstream is chosen by `HABITAT_PROVIDER` (`src/habitat/gateway/providers.py`, ADR 0013): `openai`
(qualified live), `openai-compatible` (any Responses-dialect endpoint; tested only against a fake upstream),
`anthropic` (declared, fails closed) or `none`. There is no fallback between providers.

Prices used for cost accounting are in `src/habitat/gateway/prices.py` (US$ per million tokens for
`gpt-6.2-sol`: 2.00 input, 0.10 cached input, 10.00 output), with the source and date recorded in the file.

The repository was built with Claude Code (Anthropic models) as the development harness. The builder is not an
inhabitant and is not part of the running system.

## Stack

| Component | Version (from `pyproject.toml`) |
| --- | --- |
| Python | 3.11 or newer |
| SQLite | standard library `sqlite3` |
| `mcp` (MCP server and client, streamable HTTP) | 2.3.0 |
| `openai-agents` (OpenAI Agents SDK) | 0.26.0 |
| `openai` | >=3.50, <4 |
| `starlette`, `uvicorn` | >=1.3, >=0.30 |
| `httpx2` | >=2.12 |
| `trafilatura` | >=2.0 |
| `pydantic` | >=2.7, <3 |
| `git` | system binary, for the vault |

## Runtimes and replacement

The supervisor (`src/habitat/inhabitants/supervisor.py`) knows four runtimes. Each is a separate implementation of
the same contract: two URLs, one token, a model id.

| Runtime | Module | What it is |
| --- | --- | --- |
| `openai-agents` | `runtimes/openai_agents.py` | The OpenAI Agents SDK, unmodified, given the habitat's MCP server as its only tools and the gateway as its only model endpoint. No hosted tools attached |
| `reference` | `runtimes/reference.py` | A framework-free loop: raw HTTP to the gateway plus the MCP client. Shares no loop code with the SDK runtime |
| `pydantic-ai` | `runtimes/pydantic_ai_runtime.py` | PydanticAI, a third-party agent framework from a different vendor, with a different MCP client stack (fastmcp). Optional extra: `pip install -e ".[pydantic-ai]"` |
| `scripted` | `runtimes/scripted.py` | SIMULATED. Deterministic, no model. Used by `--offline` and the tests |

`tests/test_runtime_conformance.py` starts the three model-backed runtimes as the supervisor does, against a fake
model endpoint, and checks that each uses only its token, only the given endpoints, only function tools, and relays
a tool refusal to the model instead of crashing.

**Replacement** here means: when an attempt ends without a verified result (the process exits, times out, is
killed, or verification fails before any effect has landed), the mission returns to `pending`, and the next attempt
is a new process, with a new
session, chosen by rotating through the configured runtimes (`runtimes[attempt % len(runtimes)]`; the default live
rotation is `openai-agents`, then `reference`). The new inhabitant starts with no memory of its own. It learns what
happened from `orient`: effects already completed by earlier sessions (from receipts in the ledger) and the last
checkpoint's handover note, which is labelled as advice that grants nothing. A repeated write with the same
arguments is reconciled by its idempotency key instead of being done twice
(`tests/test_end_to_end.py::test_replacement_does_not_repeat_an_effect_that_already_landed`).

If verification fails *after* an effect has landed (the note is committed and notes are create-only), another
attempt could not repair it, so the mission is blocked for the owner instead of retried. `orient` also tells a
successor which checks failed on the previous attempt.

Replacement is across runtimes, not across model providers: every model-backed runtime uses the same gateway and
the same model.

For a conversation turn the owner chooses the runtime (`POST /api/conversation/runtime`, or "Who answers next" in
the interface): a named runtime, or `rotate`, in which case each new turn is answered by the next runtime in the
list (`Supervisor.runtime_for`). The supervisor runs up to three inhabitants at once and starts conversation turns
before background work. Observed in `traces/live/07-conversation-across-domains-runtime-change-approval-and-checkins.jsonl`:
one turn answered by `openai-agents`, the next by `reference`, which said it was a different runtime with no
memory of its own and that the habitat keeps the conversation.

Observed with the real model (`traces/live/03-kill-and-cross-runtime-replacement.jsonl`): `openai-agents` wrote the
note and was killed mid-thought; `reference` resumed, read the existing note, wrote nothing new, flagged the
quarantined segments again and reported; all eleven checks passed with one note in the vault. In
`traces/live/06-kill-then-pydantic-ai-finishes.jsonl` the replacement is PydanticAI instead: two third-party
frameworks from different vendors, one mission, one note, verified.

## Deterministic versus model-driven

| Deterministic (code, no model) | Model-driven (the inhabitant) |
| --- | --- |
| Perception: source file to observation, quarantine, diagnostics | Reading and understanding the source |
| Mission creation, deduplication, grant | Deciding what to look up in the vault and what is worth verifying on the web |
| Orientation: which owner-context records are served | Judging what the source changes for this owner |
| Policy decisions on every tool call | Writing the note, choosing its path, raising tasks and flags |
| Gateway policing, attestation, spend reservation and settlement | Proposing interpretations with `remember` |
| Verification of the result | The outcome it reports |
| Kill switch, lease expiry, retries | |
| Recording an owner message and creating the turn's mission | Answering the owner, and what to look up or change to do so |
| Detectors: the morning schedule and signals over the owner's records | What a briefing or check-in says |
| Ingestion of personal record files into typed records | Proposing interpretations of the owner with `remember` |
| Organ rules (device grants, calendar ownership, limits) | Which organ tools to call |
| Recording an approval request; carrying out an approved request | Telling the owner what it asked for and why |
