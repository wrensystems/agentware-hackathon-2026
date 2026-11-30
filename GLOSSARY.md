# Glossary

The vocabulary the code uses. Paths are under `src/habitat/` unless stated.

| Term | Definition | Where |
| --- | --- | --- |
| Habitat | The persistent, governed environment: one process that owns all durable state, authority and evidence, and that inhabitants act through. | `kernel.py` (`Habitat`), `app.py` |
| Inhabitant | One short-lived OS process, started by the habitat for one attempt at one mission, with exactly two channels: MCP for action and the inference gateway for thought. | `inhabitants/supervisor.py` |
| Runtime | The loop implementation an inhabitant runs: `openai-agents`, `reference` or `scripted`. Several inhabitants can run the same runtime. | `inhabitants/runtimes/` |
| Session | The habitat's record of one inhabitant: mission, runtime, model, state (`active`, `revoked`, `exited`) and the hash of its bearer token. At most one active session per mission. | `governance/sessions.py` |
| Attestation | The gateway's check that the tool names a runtime sends to its model are all in the mission's grant. A mismatch revokes the session. | `gateway/routes.py`, `SessionRegistry.attest` |
| Responsibility | A standing kind of work the habitat is charged with, with its brief, grant and verifier. Vault Steward is the only one registered. | `contracts/missions.py`, `responsibilities/` |
| Mission | One unit of a responsibility's work, created by deterministic code in response to an observation. States: pending, claimed, reported, completed, blocked, failed, cancelled. | `missions/_service.py` |
| Lease | A session's time-limited claim on a mission. Renewed by every tool call and model call; an expired lease returns the mission to pending. | `missions/_service.py` |
| Grant | Everything a mission's inhabitant may do: tools, vault write prefixes, overwrite permission, web search and fetch, budget. Fixed when the mission is created. | `contracts/missions.py` (`Grant`) |
| Budget | The grant's limits: model calls and seconds per session, US dollars per mission, attempts per mission. | `contracts/missions.py` (`Budget`) |
| Observation | The habitat's deterministic reading of one inbound file: visible text, visible links, structure, quarantined segments and diagnostics. | `contracts/perception.py` |
| Quarantine | Content a human reader would not see, kept by the habitat as evidence with an id (`q1`) and never served verbatim to an inhabitant. | `contracts/perception.py` (`QuarantinedSegment`) |
| Diagnostic | A structural problem found in a source (bad encoding, malformed data, impossible values), with an id (`d1`). Evidence, not a conclusion. | `contracts/perception.py` (`Diagnostic`) |
| Capability | An effect the habitat performs on an inhabitant's behalf; the six effect tools are implemented as capability objects. | `contracts/capabilities.py`, `capabilities/` |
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

## Terms to avoid

- **"Agent"** on its own is ambiguous: say *inhabitant* for the process, *runtime* for the loop implementation,
  and *builder* for the coding agent that wrote this repository.
- **"Memory"** for mission progress: mission state and checkpoints are operational state; *memory records* are
  owner context. They are kept separate on purpose.
- **"Permission"** for anything an inhabitant read: only the *grant* confers authority.
- **"Task"** for a mission: a *task* is a file `task_raise` writes for the owner under `tasks/`.
- **"Log"** for the ledger: the ledger is the authoritative record, not diagnostic output.
