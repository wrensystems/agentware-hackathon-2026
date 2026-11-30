# Glossary

The vocabulary the code uses. Paths are under `src/habitat/` unless stated.

| Term | Definition | Where |
| --- | --- | --- |
| Habitat | The persistent, governed environment: one process that owns all durable state, authority and evidence, and that inhabitants act through. | `kernel.py` (`Habitat`), `app.py` |
| Inhabitant | One short-lived OS process, started by the habitat for one attempt at one mission, with exactly two channels: MCP for action and the inference gateway for thought. | `inhabitants/supervisor.py` |
| Runtime | The loop implementation an inhabitant runs: `openai-agents`, `reference`, `pydantic-ai` or `scripted`. Several inhabitants can run the same runtime. | `inhabitants/runtimes/` |
| Session | The habitat's record of one inhabitant: mission, runtime, model, state (`active`, `revoked`, `exited`) and the hash of its bearer token. At most one active session per mission. | `governance/sessions.py` |
| Attestation | The gateway's check that the tool names a runtime sends to its model are all in the mission's grant. A mismatch revokes the session. | `gateway/routes.py`, `SessionRegistry.attest` |
| Responsibility | A standing kind of work the habitat is charged with, with its brief, grant, triggers and verifier. Five are registered: `vault_steward`, `companion`, `morning_briefing`, `wellbeing_checkin`, `reflection`. Shown as *Automations* in the interface. | `contracts/missions.py`, `responsibilities/` |
| Mission | One unit of a responsibility's work, created by deterministic code in response to an observation, an owner message or a detector hit. States: pending, claimed, reported, completed, blocked, failed, cancelled. | `missions/_service.py` |
| Lease | A session's time-limited claim on a mission. Renewed by every tool call and model call; an expired lease returns the mission to pending. | `missions/_service.py` |
| Grant | Everything a mission's inhabitant may do: tools, vault write prefixes, overwrite permission, web search and fetch, per-organ `limits`, budget. Fixed when the mission is created. | `contracts/missions.py` (`Grant`) |
| Budget | The grant's limits: model calls and seconds per session, US dollars per mission, attempts per mission. | `contracts/missions.py` (`Budget`) |
| Observation | The habitat's deterministic reading of one inbound file: visible text, visible links, structure, quarantined segments and diagnostics. | `contracts/perception.py` |
| Quarantine | Content a human reader would not see, kept by the habitat as evidence with an id (`q1`) and never served verbatim to an inhabitant. | `contracts/perception.py` (`QuarantinedSegment`) |
| Diagnostic | A structural problem found in a source (bad encoding, malformed data, impossible values), with an id (`d1`). Evidence, not a conclusion. | `contracts/perception.py` (`Diagnostic`) |
| Capability | An effect the habitat performs on an inhabitant's behalf. The six original effect tools and every organ tool are capability objects; an organ's capabilities carry their own policy `rule`. | `contracts/capabilities.py`, `capabilities/` |
| Receipt | Evidence of one tool call: status, idempotency key, argument and result digests, external reference (commit sha, URL). Carried in `capability.*` events. | `contracts/missions.py` (`Receipt`) |
| Idempotency key | A digest of (mission, tool, arguments). The same request gets the same key; a vault commit with that key is returned instead of being repeated. | `kernel.py`, `capabilities/_git.py` |
| Ledger | The append-only stream of events that is the habitat's audit trail, monitoring feed and replay source. | `ledger/`, `contracts/events.py` |
| Event | One ledger entry: `seq`, timestamp, `kind`, mission, session, actor, data. | `contracts/events.py` (`Event`, `K`) |
| Checkpoint | A record of meaningful progress on a mission: what is done and the next intent. | `contracts/missions.py` (`Checkpoint`) |
| Handover note | The latest checkpoint as shown to a successor inhabitant by `orient`, labelled as advice that grants nothing. | `kernel.py` (`_orient`) |
| Orientation | What `orient` returns: mission, brief, grant, relevant owner context, source summary, completed effects and handover note. Owner context is chosen deterministically and recorded as `memory.served`. | `kernel.py`, `memory/_service.py` |
| Memory record | A typed, attributed piece of owner context. Kinds are never merged. | `contracts/memory.py` |
| `observation` (memory kind) | Something a sensor or source showed. | `contracts/memory.py` |
| `self_report` | Something the owner said about themselves. | `contracts/memory.py` |
| `source` | A claim retrieved from an external source, attributed and not endorsed. | `contracts/memory.py` |
| `interpretation` | A hypothesis someone formed; inhabitant proposals land here. | `contracts/memory.py` |
| `outcome` | A verified result of an action, linked to a receipt. | `contracts/memory.py` |
| Proposal | An `interpretation` record with status `proposed`, created by `remember`. Not part of the owner's context until the owner accepts it. | `memory/_service.py` (`propose`) |
| Mission facts | What a mission has legitimately encountered: known URLs and protected text. Egress rules check against them. | `governance/facts.py` |
| URL provenance | The rule that `web_fetch` may only fetch a URL recorded in mission facts: a visible link in the source, a search result or a link on a fetched page. | `governance/policy.py`, `governance/facts.py` |
| Protected text | Text that must not leave its context, currently a mission's quarantined text. Tool calls that would carry it out are refused. | `governance/egress.py` |
| Inference gateway | The habitat's OpenAI-compatible endpoint (`/v1/responses`). Inhabitants send model requests here with their session token; only the habitat holds the provider key. | `gateway/routes.py` |
| Reservation | The worst-case cost of a model request, recorded in the spend ledger before the request is forwarded and settled to actual cost afterwards. | `gateway/spend.py` |
| Kill switch | One action that engages a persisted flag, revokes all sessions, cancels in-flight calls, terminates inhabitant processes and releases missions. | `governance/kill.py` |
| Verification | The responsibility's deterministic, model-free check of a reported mission against the vault and the ledger. | `kernel.py` (`verify`), `responsibilities/vault_steward/verify.py` |
| Replacement | A new attempt at a mission by a new inhabitant, usually on the next runtime in the rotation, that continues from habitat state. | `inhabitants/supervisor.py` |
| Organ | A territory of the owner's world attached to the habitat: inspectable state, capabilities with their own rules, owner actions, and a `simulated` flag. Four are attached: `life`, `calendar`, `tasks`, `home`. | `contracts/world.py`, `kernel.py` (`attach`), `life/`, `organs/` |
| Owner action | Something the owner does to an organ's state directly, outside any inhabitant, through the owner API. Recorded with actor `owner`. | `contracts/world.py` (`owner_actions`, `owner_act`), `api.py` |
| Simulated | Said of an organ or capability whose state is a labelled stateful simulation, not a real device or service. Today only the home. Results, receipts and `world.changed` events carry `simulated: true`. | `organs/home/` |
| Conversation | Threads of messages between the owner and whoever is inhabiting, held as habitat state, not inside any runtime. | `contracts/conversation.py`, `conversation/` |
| Thread | One conversation: an ordered list of messages with roles `owner`, `inhabitant` or `habitat`. | `contracts/conversation.py` (`Thread`, `Message`) |
| Notices | The single standing thread for things said without being asked: briefings, check-ins, and habitat messages that belong to no conversation. | `ConversationStore.notices` |
| Turn | One owner message and the mission created to answer it. Each turn is a fresh inhabitant. | `kernel.py` (`owner_says`) |
| Trigger | One of the three deterministic ways a responsibility's work begins: an inbox observation (`accepts`), an owner message (`on_message`), or a detector hit (`detect`). | `contracts/missions.py` (`Responsibility`) |
| Detector | A responsibility's `detect` function: pure code over the clock, memory, organ state and the ledger that returns trigger hits, each with a dedupe key that can fire only once. | `contracts/missions.py` (`TriggerHit`, `DetectContext`), `kernel.py` (`detect`) |
| Approval | A recorded request for one exact capability call that policy refused with `needs_owner`. States: pending, granted, denied, used, expired (after 24 hours), not_exercised (approved but blocked by the re-check). Only the owner decides it. | `approvals.py` |
| Owner-approved | Said of a call the habitat carried out because the owner approved it. Before executing, the kernel re-checks the request and proceeds only if it is allowed or still refused by the same rule the owner approved; the capability context then carries `owner_approved=True`; the event's actor is `owner`. | `kernel.py` (`decide_approval`) |
| Domain | The area of the owner's life a memory record belongs to, such as `sleep`, `physiology`, `journal`, `belief`. Also the organ a tool belongs to, in `orient`'s tools by domain. | `contracts/memory.py`, `kernel.py` (`ToolSpec`) |
| Signal | A deterministic description of what the owner's numbers did over a window (for example `sleep_debt`, `low_recovery`, `mood_dip`), computed by the life organ. It describes; it does not diagnose. | `life/_analysis.py` |
| Companion | The responsibility that answers the owner in conversation: one mission per owner message. | `responsibilities/companion/` |
| Interactive | Said of a responsibility whose missions have the owner waiting. The supervisor starts them before background work and lets the owner choose their runtime. | `contracts/missions.py`, `inhabitants/supervisor.py` |
| Automation | The interface's name for a responsibility. The code, the API and the ledger still say *responsibility*; the earlier interface (`/classic`) said "Charges". | `console/static/view-automations.js` |
| Connector | How the habitat reaches an external source belonging to a territory, distinct from an organ: an organ is a territory inhabitants act on through governed tools; a connector is driven by the owner API, gives inhabitants no tools, and may reach only what the operator's environment named at start. Statuses: `connected`, `available`, `experimental`, `simulated`, `planned`, `error`. | `contracts/connectors.py`, `connectors/`, `docs/CONNECTORS.md` |
| Relationship (cognitive) | An `interpretation` record whose `evidence_refs` name 2 to 8 other records, with a relation from a fixed vocabulary (`co_occurs`, `precedes`, `echoes`, `contrasts`, `revises`, `supports`, `may_explain`), a statement, why it may matter, the proposer and their confidence. An inhabitant proposes one with `relate`; it is a hypothesis, never an inferred cause. | `insight/` |
| Provider | The inference service the gateway forwards model calls to, chosen by `HABITAT_PROVIDER` (`openai`, `openai-compatible`, `anthropic` declared only, `none`). Distinct from a *runtime*, the loop an inhabitant runs: three runtimes are qualified live, one provider. There is no fallback between providers. | `gateway/providers.py`, `docs/adr/0013-inference-providers.md` |
| Proactivity preferences | The owner's settings for unprompted work: on/off, quiet hours, a daily cap on unprompted missions, snooze. Enforced in `Habitat.detect`; inbox files, conversation and "Run now" are not held back. | `preferences/`, `kernel.py` (`detect`) |

## Terms to avoid

- **"Agent"** on its own is ambiguous: say *inhabitant* for the process, *runtime* for the loop implementation,
  and *builder* for the coding agent that wrote this repository.
- **"Memory"** for mission progress: mission state and checkpoints are operational state; *memory records* are
  owner context. They are kept separate on purpose.
- **"Permission"** for anything an inhabitant read: only the *grant* confers authority.
- **"Task"** for a mission: a *task* is either a file `task_raise` writes for the owner under `tasks/` in the vault,
  or an item in the tasks organ (`task_add`). Neither is a mission.
- **"Log"** for the ledger: the ledger is the authoritative record, not diagnostic output.
