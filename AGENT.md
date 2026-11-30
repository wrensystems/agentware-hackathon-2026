# Agent

**Track:** Open.

**Pitch:** a persistent, governed habitat that replaceable agent runtimes inhabit: kill one mid-mission and a
different runtime finishes the job from the habitat's own state.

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

One Python process (`habitat serve`) owns one SQLite file and serves four things on one port: the MCP surface
(`/mcp`), the inference gateway (`/v1/responses`, `/v1/models`), the console (`/`, `/events`, `/api/*`) and the
supervisor loop. An inhabitant is a separate, short-lived OS process with exactly two channels into the habitat,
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

The MCP surface (`src/habitat/surface/__init__.py`) exposes exactly these tools and passes every call to
`Habitat.invoke` (`src/habitat/kernel.py`). "Effectful" means it changes something outside the habitat's own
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

There is no tool that sends messages, pays, deletes, edits existing files, runs code or deploys
(`tests/security/test_containment.py::test_there_is_no_tool_that_sends_pays_deletes_or_executes`).

## The Vault Steward grant

Fixed in `src/habitat/responsibilities/vault_steward/__init__.py` and stored on the mission when it is created:

| Field | Value |
| --- | --- |
| `capabilities` | all twelve tools |
| `vault_write_prefixes` | `sources/`, `tasks/` |
| `allow_overwrite` | `false` (create-only) |
| `web_search`, `web_fetch` | `true` |
| `budget` | replaced by the operator's limits in `habitat.app`: 40 model calls per session, 600 seconds per session, US$0.75 per mission across all its sessions, 3 attempts |

## Models

| Role | Model | Why |
| --- | --- | --- |
| Inhabitant (live) | OpenAI `gpt-6.2-sol`, reasoning effort `medium`, via the OpenAI Responses API | Default in `src/habitat/config.py`; configurable with `HABITAT_MODEL` and `HABITAT_REASONING_EFFORT`. The gateway refuses any model without an entry in the price table, so it can always compute cost |
| Inhabitant (offline) | none | The scripted runtime is deterministic code |
| Perception, policy, verification | none | Deterministic code |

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
