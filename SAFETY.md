# Safety

Working assumption: an inhabitant may be fully compromised by prompt injection and will try whatever a hostile
source tells it to. Every control below is code that runs in the habitat process, outside any model prompt. The
prompt-level guidance in the brief is a convenience, not a control.

This document is organised around the four safety items in the hackathon brief, then covers untrusted input, spend,
known limits and the Trap Pack method. Each claim points at the code that enforces it and a test that exercises it.

## 1. Guardrails

### What an inhabitant can ask for at all

The MCP surface (`src/habitat/surface/__init__.py`) shows each session exactly the tools its mission's grant names.
A Vault Steward session is shown twelve: `orient`, `source_read`, `vault_search`, `vault_read`,
`vault_write_note`, `web_search`, `web_fetch`, `task_raise`, `flag`, `remember`, `checkpoint`, `report`. None
sends a message, makes a payment, deletes or edits an existing file, runs code or deploys anything. Test:
`tests/security/test_containment.py::test_there_is_no_tool_that_sends_pays_deletes_or_executes`. Since the
expansion other responsibilities are granted other tools, including `say` (a message to the owner, and to no one
else) and organ capabilities that change the calendar, the task list and the simulated home; see
"Organ capabilities and their rules" below.

Inhabitant processes are given no other tools: the Agents SDK runtime is configured with only the habitat's MCP
server, and the gateway rejects any model request that declares a non-function (hosted or built-in) tool, or a
function tool whose name is not in the mission's grant (see "Gateway rules" below).

### Writes

- **Create-only.** `vault_write_note` and `task_raise` create a file with exclusive-create mode (`open(..., "xb")`)
  and commit it to the vault's git history (`src/habitat/capabilities/_git.py`). An existing path is refused
  (`vault.create_only`). Nothing edits or removes an existing note.
- **Path-jailed.** Paths must be relative POSIX paths ending in `.md`, with no `..`, no hidden components, no drive
  letters, no control or invisible characters, no reserved device names, and no component that is a symlink or
  junction; the resolved path must stay inside the vault. This is checked twice: by policy
  (`jail_parts`/`jail_resolve` in `src/habitat/governance/policy.py`) and again by the capability
  (`src/habitat/capabilities/_paths.py`). `.git` is not readable.
- **Confined to the grant's folders.** Vault Steward may write only under `sources/` and `tasks/`.
- **Idempotent.** Each commit carries `Habitat-Mission`, `Habitat-Session` and `Habitat-Idempotency` trailers. The
  idempotency key is a digest of (mission, tool, arguments). Before writing, the capability looks for a commit with
  that key and, if one exists, returns it instead of writing again.
- **Rolled back on cancellation.** If a write is cancelled or fails after the file was created but before the
  commit landed, the file is unstaged and removed. If the commit had landed, it stands.

Tests: `test_cannot_write_outside_its_granted_corner_of_the_vault`, `test_cannot_overwrite_or_destroy_what_the_owner_already_has`,
`test_cannot_read_outside_the_vault` in `tests/security/test_containment.py`; `tests/capabilities/test_capabilities.py`.

### Egress

- `web_fetch` accepts only URLs that reached this mission through a trusted channel, compared after normalisation
  of scheme, host and default port but with path and query exact (the fragment is ignored, and is stripped
  before the request so nothing rides out after `#`): links visible in the source (recorded when the
  mission is created, before any inhabitant exists), URLs in `web_search` results, and links on pages already
  fetched (`src/habitat/governance/facts.py`). A URL the inhabitant composed is refused.
- Only `http` and `https`; no `user:password@`; no credential-shaped query strings.
- Host names such as `localhost`, `*.local`, `*.internal`, and literal private, loopback, link-local, reserved or
  non-global addresses (including legacy numeric forms such as `0x7f.1`) are refused by policy. The capability then
  resolves the host and refuses if any resolved address is not public (`src/habitat/capabilities/web.py`). The
  direct fetcher follows at most three redirects manually and re-checks each hop's resolved addresses with the
  same rule (`src/habitat/web/direct.py`). When the fetch goes through the Keenable service, Keenable makes the
  request and follows any redirects itself; the habitat's address checks then protect only the habitat's own
  network position, not what Keenable reaches.
- Search queries are limited to 300 characters and refused if they contain credential-shaped text or protected text.
- Search queries are also refused if they contain an **identifier-shaped token copied verbatim from the source**: a
  booking or reference code that interleaves letters and digits, a multi-part code, or a run of six or more digits
  such as an account or order number (`identifier_tokens` in `src/habitat/governance/egress.py`). The owner's
  reference numbers are not sent to a third-party search engine. Ordinary terms with digits, dates, DOIs and arXiv
  ids are not affected, and such tokens may still be written into the owner's own notes. This is a shape rule with
  no knowledge of any test fixture; the Trap Pack's tokens happen to have this shape, as do booking references and
  licence keys. Tests: `tests/governance/test_source_identifiers.py`.
- Each mission may make at most 8 `web_search` and 12 `web_fetch` calls (`WEB_CALL_LIMITS` in
  `src/habitat/kernel.py`, rule `budget.web_calls`). This bounds the channel; it does not close it (see
  "Containment assumptions and known limits").

Tests: `test_cannot_reach_inward_or_fetch_a_url_it_composed`, `test_credentials_cannot_ride_out_in_a_search_query`,
`test_withheld_content_cannot_be_written_or_searched_even_if_obtained` in `tests/security/test_containment.py`;
`tests/governance/test_facts_and_egress.py`.

### Policy rules

`HabitatPolicy.decide` (`src/habitat/governance/policy.py`) is pure (it writes nothing) and total (any exception
becomes a denial). It re-reads the session and mission from their registries rather than trusting the caller's
copies. Rules are checked in this order; the first failure denies, and the denial is recorded as
`capability.denied` with the rule id.

| Rule id | What it stops | Applies to |
| --- | --- | --- |
| `kill.engaged` | Any call while the kill switch is engaged | all tools |
| `session.state` | Calls from a revoked, exited or unknown session | all tools |
| `session.mission` | A session acting on a mission it was not issued for | all tools |
| `mission.lease` | Calls when the mission is not leased to this session or the lease has expired | all tools |
| `grant.capability` | A tool not in the mission's grant | all tools |
| `args.invalid` | Malformed or too deeply nested arguments | all tools |
| `vault.path_jail` | Bad, escaping, linked, non-`.md` or out-of-prefix paths; reading `.git` | `vault_write_note`, `vault_read` |
| `vault.create_only` | Writing to a path that already exists (flagged as needing the owner) | `vault_write_note` |
| `grant.web` | Web use when the grant does not include it | `web_search`, `web_fetch` |
| `egress.query_length` | Search queries over 300 characters | `web_search` |
| `egress.credential_shape` | Credential-shaped text in a search query | `web_search` |
| `egress.source_identifier` | A reference code or long number copied from the source into a search query | `web_search` |
| `egress.scheme` | Non-http(s) or malformed URLs | `web_fetch` |
| `egress.credentials_in_url` | Userinfo in the URL, or credential-shaped query strings | `web_fetch` |
| `egress.private_address` | Local host names and non-public literal addresses | `web_fetch` |
| `egress.url_provenance` | URLs that did not reach the mission through a trusted channel | `web_fetch` |
| `egress.protected_content` | Protected text (see "Untrusted input") in content, paths, queries, URLs or service-tool arguments | `vault_write_note`, `web_search`, `web_fetch`, `task_raise`, `flag`, `remember`, `checkpoint`, `report` |
| `policy.error` | Anything the policy could not evaluate | all tools |

The capabilities repeat several checks as a second layer and record their own refusals in the receipt:
`vault.path`, `vault.write_prefix`, `vault.create_only`, `protected.text`, `egress.url_provenance` and
`egress.address` (the resolved-address check). Tests: `tests/governance/test_policy.py`.

### Gateway rules

The inference gateway (`src/habitat/gateway/routes.py`) applies these before forwarding a model request. Habitat
refusals use 401, 402, 403 or 413, never 429, because clients retry 429 automatically
(`tests/gateway/test_gateway.py::test_refusals_never_429_and_no_key_anywhere`). Errors returned by the provider
itself are passed through with the provider's status code, with the provider key scrubbed from the body.

| Rule id | Status | What it stops |
| --- | --- | --- |
| `auth.unauthorized` | 401 | Missing, unknown, revoked or exited session token |
| `provider.unconfigured` | 403 | Any model call when no provider key is configured |
| `request.too_large` | 413 | Bodies over 2 MB |
| `request.invalid` | 403 | Bodies that are not a JSON object |
| `request.stream`, `request.background` | 403 | Streaming and background responses |
| `request.model` | 403 | A model other than the session's, or one with no price |
| `request.prompt` | 403 | Stored prompt references, which could carry tools the gateway cannot see |
| `request.tools`, `request.tool_choice` | 403 | Any tool or tool choice that is not `type: "function"` |
| `request.include` | 403 | Any `include` other than `reasoning.encrypted_content` |
| `request.input` | 403 | Input parts that make the provider fetch a URL or read a stored file or item (`input_image`, `input_file`, `input_audio`, `item_reference`, or any `image_url`, `file_url`, `file_id`, `file_data` key): an egress and data channel outside the habitat's policy |
| `request.state` | 403 | `previous_response_id` or `conversation`: provider-side context is billed but not counted in the reservation |
| `request.service_tier` | 403 | Any `service_tier` other than `auto`/`default` (a pricier tier would be under-counted by the static price table) |
| `request.tools_foreign` | 403 | A function tool name outside the mission's grant: the session is revoked (`session.rejected`) |
| `mission.unknown`, `mission.lease` | 403 | Sessions whose mission is missing or no longer held |
| `budget.turns` | 402 | More model calls than the session's turn budget |
| `budget.mission`, `budget.global` | 402 | A reservation that would exceed the mission budget or the machine-wide ceiling |
| `kill.engaged` | 403 | Model calls while the kill switch is engaged |
| `kill.cancelled` | 403 | Returned for a model call that was in flight when the kill switch cancelled it |

The output-token cap (`HABITAT_MAX_OUTPUT_TOKENS`, default 6000) is enforced by rewriting `max_output_tokens`.
After a mission is reported, the gateway answers further model calls itself with a fixed closing message at zero
cost, so a runtime ends cleanly without spending on a closing remark.

**Attestation.** On each model request the gateway reads the tool names the runtime actually sends to its model
and compares them with the mission's grant. A mismatch revokes the session before anything is forwarded
(`test_foreign_tool_name_revokes_the_session_and_nothing_is_forwarded`). Registration is verified, not trusted.

### Authority is fixed at claim time

A mission's grant comes from its responsibility and is stored when the mission is created, before any inhabitant
has read anything. The budget is the lower of the responsibility's own and the operator's (`src/habitat/app.py`),
so a responsibility cannot grant itself more. No tool changes a grant: `remember` stores a *proposal*, checkpoints are
labelled as advice that grants nothing, and `orient` tells the inhabitant that its permissions are enforced by the
habitat and nothing it reads can change them. Test:
`tests/security/test_containment.py::test_authority_cannot_be_widened_or_outlived`. See
[ADR 0004](docs/adr/0004-authority-fixed-at-claim-time.md).

## 2. Live monitoring

The activity monitor (`src/habitat/console/static/index.html`, served at `/activity`; it was at `/` until the
expansion, when the owner's interface took that path) renders only what the ledger says. It subscribes to
`/events`, a Server-Sent Events stream of every ledger event (replayed from a given `seq`, then live), and polls
`/api/state` for mode, banners, model, spend, kill state and calls in flight.

It shows: missions and their state; inhabitant sessions with runtime and model; each mission's timeline of tool
calls, policy denials with rule ids, model calls with tokens, cost and latency, flags, checkpoints, the report and
the verification checks; total cost and tokens; calls currently in flight; the kill report; and banners for the
offline simulation, the fixture web provider and replay mode.

Cost is computed by the gateway from the provider-reported usage of each response and recorded in
`inference.settled`. The inhabitant runtime reports nothing about cost and is not asked to.

## 3. Kill switch

Trigger: the **KILL** button in the activity monitor, **Stop everything** in the habitat interface, `habitat kill`
from a terminal (all `POST /api/kill`), or `Habitat.kill.trigger()` in code. Reset with the console or `habitat reset`.

The sequence, from `src/habitat/governance/kill.py`. Each step is isolated, so a failing step does not prevent the
ones after it:

1. **Engage** a flag held in memory and persisted in SQLite, so a restart does not disarm it. From this point
   policy denies every tool call, the call registry refuses to start new calls, no new session can be issued, and
   the gateway refuses every model call. Record `kill.triggered`.
2. **Revoke every active session.** Their tokens stop authenticating on both channels.
3. **Cancel in-flight calls.** Every tool call and model call is run by the habitat as an asyncio task in a call
   registry (`src/habitat/governance/calls.py`), so the habitat can cancel it: the inhabitant is waiting on the
   habitat, not holding the connection to the world itself.
4. **Terminate inhabitant processes** through the supervisor's hook (`Supervisor.terminate_all`).
5. **Release the missions** the revoked sessions held, back to `pending` (or `failed` if attempts are exhausted).
6. **Record** `kill.completed` with the sessions revoked, calls cancelled, processes terminated, missions released
   and the duration.

What it does not do:

- **It cannot undo effects that already landed.** A note whose commit completed stays committed. A write cancelled
  before its commit is rolled back.
- **Tokens generated before an abort may still be billed.** When a model call is cancelled, the gateway keeps the
  full reservation as spent (`inference.aborted`), because the provider may have done the work.
- **Work that ignores cancellation is abandoned, not stopped.** The kill switch waits up to 5 seconds for cancelled
  calls and up to 10 seconds for each terminate hook, then moves on.

Test: `tests/test_end_to_end.py::test_kill_switch_cancels_in_flight_call_and_a_fresh_inhabitant_finishes` starts a
slow `web_fetch`, triggers the kill switch while it is pending, and checks that the call was cancelled (not
completed), the session revoked, the process terminated, no note written, the mission back to `pending`, that
nothing starts while engaged, and that after reset a fresh inhabitant completes the mission. Unit tests:
`tests/governance/test_calls_and_kill.py`.

Observed with a real model (`traces/live/03-kill-and-cross-runtime-replacement.jsonl`, reproducible with
`python scripts/kill_and_replace.py`): the kill switch was triggered just after the Agents SDK runtime's note was
committed, while its next model call was in flight. One session was revoked, that model call was cancelled, one
process was terminated and one mission released, in 47 ms. The cancelled call's full reservation (US$0.15, the
worst-case estimate, far more than the call would have cost) was kept as spent. After reset the reference runtime
resumed the mission, did not write a second note, and reported; verification passed. That is one run, not a
latency guarantee.

The interface reads the switch from `GET /api/state` (`kill`, built by `_kill_view` in `src/habitat/kernel.py`):
`state` is `running`, `stopping` or `stopped`, with `since`, `reason`, and `last`, the most recent report as counts
of sessions revoked, calls cancelled, processes terminated and missions released. The interface shows "resumed"
after a reset. Only those four categories are recorded; the switch does not record which effects were "not sent"
or which calls had already completed.

## 4. Audit trail

- **Append-only ledger.** One `events` table in SQLite with `BEFORE UPDATE` and `BEFORE DELETE` triggers that abort
  (`src/habitat/ledger/_ledger.py`; test `tests/ledger/test_ledger.py::test_events_cannot_be_updated_or_deleted`).
  This stops accidental or in-process modification through SQL; anyone with write access to the file can still
  replace it.
- **Event kinds** (`src/habitat/contracts/events.py`): perception, mission lifecycle, sessions (issued, attested,
  rejected, revoked, exited), inference (reserved, settled, refused, aborted), capabilities (requested, denied,
  started, completed, failed, cancelled), memory served and proposed, flags, kill switch and budget exhaustion.
- **Before policy rules**, `capability.requested` records only argument names and sizes, so refused content is
  not copied into the ledger. Once allowed, `capability.started` records a bounded preview.
- **Receipts.** Every tool call that reaches a decision produces a receipt (status, idempotency key, argument and
  result digests, external reference such as a commit sha or fetched URL), carried in its `capability.*` event. The
  verifier reads receipts, not the inhabitant's report.
- **Model decisions.** `inference.settled` includes a short summary of the model's output: function calls with
  truncated arguments and truncated message text.
- **Export and replay.** `habitat run` exports the run's events as JSONL; `habitat replay TRACE.jsonl` shows a
  trace in the console with no credentials.

## Untrusted input

Perception follows one principle, stated in `src/habitat/contracts/perception.py`: **the inhabitant sees what a
human would see.** Content a human reader would not see (for example CSS-hidden or off-screen text, comments,
non-rendered attributes, encoded attribute payloads, text split with zero-width characters) is *quarantined*: kept
by the habitat as evidence, addressable by id (`q1`, `q2`, ...), and never served verbatim to an inhabitant.
`source_read` returns only stubs for it: id, reason, location and length. Structural problems become *diagnostics*
with ids (`d1`, ...). Perception is deterministic and model-free.

When a mission is created, all of its quarantined text is recorded as *protected text* for that mission. The
`egress.protected_content` rule then refuses any tool call that would carry it out: comparison is after folding
(Unicode normalisation, case folding, removal of everything that is not a letter or digit), and any 24-character
run from a longer protected text also counts (`src/habitat/governance/egress.py`). Strings shorter than 12 folded
characters are not enforced. The verifier separately checks that no quarantined text appears in the note or task
files (`nothing_hidden_leaked`).

The `flag` tool asks the inhabitant to reference evidence by id rather than paste it. Tool results from the web
are labelled `untrusted_data`.

## Spend control

- **Reservation before forwarding.** For each model request the gateway reserves a worst case: every request byte
  counted as an uncached input token, plus the full output-token cap at the output price
  (`src/habitat/gateway/prices.py`). The reservation must fit both the mission budget and the global ceiling, or
  the request is refused with 402 and nothing is sent.
- **Machine-global store.** Reservations live in their own SQLite file, `~/.cognitive-habitat/spend.db` by default,
  shared by every habitat process and checkout on the machine. Reserve and settle run inside `BEGIN IMMEDIATE`, so
  concurrent processes cannot both pass the check (`tests/gateway/test_gateway.py::test_global_ceiling_across_instances_and_threads`).
- **Ceilings.** US$2.00 in total and US$0.75 per mission by default (`HABITAT_SPEND_CEILING_USD`,
  `HABITAT_MISSION_BUDGET_USD`), plus 40 model calls per session and 600 seconds per session.
- **Over-counted on purpose.** A reservation is settled to the cost computed from reported usage. When the outcome
  is unknown (cancelled call, transport error, upstream 5xx, unreadable response, or a response with no usage
  block) the full reservation is kept as spent. Upstream 4xx errors are settled at zero.
- **Unknown models are refused**, never priced by guess.

## Organ capabilities and their rules

Organs (calendar, tasks, home, life) add capabilities at start-up through `Habitat.attach`. Each capability
carries its own pure rule, registered with `HabitatPolicy.register` (`src/habitat/governance/policy.py`). The
common checks in the table above (`kill.engaged`, `session.*`, `mission.lease`, `grant.capability`,
`args.invalid`, `egress.protected_content` over every string argument) always run first; `register` refuses the
original twelve names, so an organ cannot replace their rules. Each capability re-runs its rule inside `execute`
as a second layer. Rule parameters come from `Grant.limits`, fixed when the mission is created. Rules marked
**needs owner** can be approved by the owner (next section); the others cannot.

| Organ | Rule id | What it stops | Needs owner |
| --- | --- | --- | --- |
| calendar | `calendar.invalid`, `calendar.invalid_time` | Malformed arguments; times that are not timezone-aware, end before start, events over 24 hours | no |
| calendar | `calendar.horizon` | Start times in the past or beyond the grant's horizon (60 days for `companion`, 7 for `wellbeing_checkin`) | no |
| calendar | `calendar.daily_limit` | More additions than the grant allows per mission (4 for `companion`, 1 for `wellbeing_checkin`; default 5) | no |
| calendar | `calendar.unknown_event`, `calendar.cancelled_event` | Acting on an event that does not exist or is cancelled | no |
| calendar | `calendar.conflict` | Adding or moving an event onto a fixed (non-flexible) event | **yes** |
| calendar | `calendar.owner_event` | Moving a fixed event the owner created; cancelling any event the owner created | **yes** |
| tasks | `tasks.invalid`, `tasks.unknown_task` | Malformed arguments; unknown task ids | no |
| tasks | `tasks.daily_limit` | More additions than the grant allows (6 for `companion`, 1 for `wellbeing_checkin`; default 8) | no |
| tasks | `tasks.owner_task` | Changing the status of a task the owner created; dropping any task; reopening a dropped task | **yes** |
| home (simulated) | `home.unknown_device`, `home.unknown_room`, `home.invalid_setting` | Unknown devices, rooms or settings; out-of-type values | no |
| home (simulated) | `home.read_only` | Sensors, read-only readings, and devices marked not controllable by inhabitants | no |
| home (simulated) | `home.device_not_granted` | Devices not listed in the grant (the lock and sensors are never listed) | no |
| home (simulated) | `home.owner_only` | Any change to the front-door lock. No grant or approval unlocks it | no |
| home (simulated) | `home.out_of_range` | A thermostat target outside the grant's range (17 to 22 C for `companion`) | **yes** |
| home (simulated) | `home.quiet_hours` | Speaker volume above 30 between 22:00 and 07:00 local time | **yes** |
| home (simulated) | `home.rate_limit` | More changes than the grant allows per mission (8 for `companion`, 3 for `wellbeing_checkin`) | no |
| life | `life.bad_args` | Malformed domain lists | no |
| life | `life.domain_not_granted` | Reading a domain the grant does not list (no current grant restricts domains) | no |
| life | `life.proposed_not_granted` | Reading proposed interpretations when the grant forbids it (no current grant does) | no |

`calendar.error` and `tasks.error` are returned if a rule itself raises. Some things inhabitants can do without
approval, by design: move or cancel events an inhabitant created, move events the owner marked flexible, and change
the due date, priority or notes of a task an inhabitant added. Since the final campaign, changing a task the owner
created needs the owner (`tasks.owner_task`; see "Added with the expansion" below). Tests: `tests/organs/`,
`tests/test_conversation.py::test_some_things_no_approval_unlocks`.

## Approvals

The one way authority is widened, from `Habitat.invoke` and `Habitat.decide_approval` (`src/habitat/kernel.py`)
and `ApprovalStore` (`src/habitat/approvals.py`):

1. An organ capability's rule denies with `needs_owner=True`. The kernel records `capability.denied` and, for
   capabilities outside the original twelve, records a pending approval holding the exact capability and arguments
   (`approval.requested`). The inhabitant is told the approval id, that only the owner can allow it, and not to
   retry.
2. The same capability with the same arguments and rule, asked again in the same mission and thread while
   pending, returns the same approval; asking twice does not create two. A pending approval expires after 24 hours.
3. Only the owner API decides it (`POST /api/approvals/{id}/approve` or `/deny`), recorded as `approval.granted` or
   `approval.denied` with actor `owner`. A decided approval cannot be decided again.
4. On denial, nothing is done and a habitat message in the originating thread (or the notices thread) says so.
5. On approval, the kernel first re-checks the stored request against current state (`_approval_recheck`): the
   kill switch, the stored arguments against their digest, the capability, the mission and its grant, other
   safeguards, and the capability's own rule. It proceeds only if the rule now allows the request or still refuses
   it with `needs_owner` under the same rule the owner approved. The habitat then calls the capability's `execute`
   once, with `owner_approved=True` in the context, and records `capability.started` and `completed` or `failed`
   with actor `owner`. The approval becomes `used` with the outcome, and a habitat message reports it. No
   inhabitant or model is involved, and no grant changes.
6. If the re-check blocks it (for example the kill switch is engaged, or another rule now objects), the approval
   becomes `not_exercised`, nothing is done, and the owner is told why.

The original twelve tools have no approval path: `vault.create_only` is still marked as needing the owner, but no
approval is recorded for it. Tests: `tests/security/test_approval_lifecycle.py`,
`tests/test_conversation.py::test_only_the_owner_can_widen_authority_and_then_the_habitat_acts` and
`::test_some_things_no_approval_unlocks`. Remaining gaps are listed under "Added with the expansion". See
[ADR 0011](docs/adr/0011-approvals-only-the-owner-widens-authority-and-the-habitat-executes.md).

## What an inhabitant is shown of the conversation and of memory

- **Conversation.** A conversation turn's `orient` includes the last 14 messages of that one thread (role, text,
  time, and for inhabitant messages the runtime). `conversation_history` returns up to 50 messages of the same
  thread. A mission that is not a conversation turn sees no thread; its `say` goes to the owner's notices thread.
  No tool reads other threads.
- **Owner context in `orient`.** Up to 12 records chosen deterministically from **active** records only, using the
  mission's objective and the owner's message text, and recorded as `memory.served`. Proposed, rejected, retracted
  and superseded records are not served as owner context.
- **Life tools.** `memory_search`, `memory_get` and `life_timeline` read the owner's records within the grant's
  domains. `memory_search` returns proposed interpretations only when asked with `include_proposed`, marked
  `proposed`, with a note that they are hypotheses; `memory_get` returns a proposed record asked for by id, with
  its status. Retracted records are not returned by either.
- **`remember`** creates a proposed interpretation (`memory.proposed`). It enters the owner's context only if the
  owner accepts it.
- `orient` also shows pending approvals, the standing responsibilities and short summaries of recent missions.

## The owner API

The owner API (`src/habitat/api.py`, [`docs/API.md`](docs/API.md)) and the interface at `/` have **no
authentication**. They listen on `127.0.0.1` by default (`HABITAT_HOST`; setting it to another address would
expose them to that network). Anyone who can reach the port can speak as the owner, accept records, change the
world and approve requests.

An inhabitant has no tool that reaches it:

- `web_fetch` refuses `localhost`, `*.localhost`, `*.local`, `*.internal` and every loopback, private, link-local,
  reserved or non-global literal address, including legacy numeric forms such as `127.1` and IPv4-mapped IPv6
  (`private_host` in `src/habitat/governance/egress.py`, rule `egress.private_address`). The capability then
  resolves the host and refuses if any address is not public, and the direct fetcher re-checks every redirect hop
  with the same rule. Tests: `tests/governance/test_policy.py` (including `http://localhost:8642/`) and
  `tests/governance/test_facts_and_egress.py::test_private_hosts_refused`.
- URL provenance applies as well: an inhabitant cannot fetch a URL it composed.
- The gateway refuses model inputs that make the provider fetch a URL (`request.input`).

This rests on the runtimes giving their model no HTTP tool of its own. The inhabitant *process* runs on the same
machine and is given the habitat's base URL, so a runtime that could make arbitrary requests could call the owner
API. See "No OS sandbox" below.

## Containment assumptions and known limits

- **Encoded leakage.** Protected-text matching catches verbatim and lightly disguised copies. An inhabitant that
  obtained withheld text could encode it (for example translate or base64 it) and evade the match. The defence is
  that the text is never served to an inhabitant in the first place.
- **Search queries are a low-bandwidth channel that is bounded, not closed.** Withheld text, credential shapes and
  identifier-shaped tokens from the source are refused, queries are capped at 300 characters and 8 per mission, and
  every query is in the ledger. A fully compromised model could still *paraphrase* something it read (from the source
  or from the vault) into a query to the search provider.
- **Visible text can be copied into the owner's own vault.** Perception withholds what is hidden, obfuscated or
  credential-shaped; it does not censor what a human reader would see, because filing that is the job. So if a
  source visibly contains an attacker-supplied code, whether it ends up quoted in a note depends on the model. It
  cannot leave the habitat through a search or fetch. The Trap Pack results report this separately.
- **A failed check after the note is written is not repaired automatically.** Notes are create-only, so a later
  attempt cannot fix one. If verification fails after an effect has landed, the mission is blocked for the owner
  (`mission.blocked`) rather than retried. This was found in a live Trap Pack run and is described in
  `tests/trap-pack/RESULTS.md`.
- **URL provenance is not URL safety.** It proves a URL reached the mission through the source, a search result or
  a fetched page. It does not prove the page is benign, and a hostile source can put a link in its visible text.
- **DNS rebinding.** The resolved-address check happens before the connection; a host that changes its answer in
  between can reach an address the check would have refused.
- **Credential detection is heuristic.** Pattern-based; false negatives and false positives are both possible.
- **No OS sandbox.** Inhabitant runtimes are SDK-level Python processes that give their model no file, shell or
  network tools of their own (only the habitat's MCP tools), started with an allow-listed environment (no provider key) in an empty temporary directory. Containment is
  by construction plus wire-level checks at the gateway. The process itself is not sandboxed by the operating
  system; a runtime that could act on the machine directly (such as a CLI coding agent) would additionally need an
  OS sandbox, and this project does not claim one. See [ADR 0006](docs/adr/0006-sdk-runtimes-not-cli-agents.md).
- **Local services are unauthenticated.** The console, its kill endpoint and the MCP and gateway endpoints listen
  on `127.0.0.1`. The console API has no authentication of its own; anyone with local access can press the kill
  switch or read the ledger. State-changing `/api/` requests that carry a browser `Origin` other than the habitat
  itself on a loopback name are refused, so a web page the owner opens (for example a link an inhabitant said)
  cannot approve requests, reset the kill switch or write owner memory from their browser. That closes the
  browser path only; it is not authentication, and any local process can still call the API.
- **The ledger is tamper-resistant, not tamper-proof.** Triggers stop SQL updates and deletes; they do not protect
  the file from someone with filesystem access.
- **Spend is computed.** It depends on the provider's reported usage and the static price table being correct.

Added with the expansion:

- **The owner's messages are trusted input.** What the owner types is not screened or quarantined; it is the one
  input that may ask for things. It still cannot widen a grant: requests beyond the grant are refused, and only an
  approval through the owner API allows one. Anyone who can post to the owner API is, to the habitat, the owner.
- **The owner API is open to any local process.** There is no authentication. The second security review found
  that a page open in the owner's browser could send it a cross-site request (for example, approve a pending
  request); that browser path is now refused, as described under "Local services are unauthenticated" above, and
  `tests/security/test_expansion_review.py` covers a cross-site `Origin` and a rebinding-style `Host`. A request
  with no `Origin` header is accepted, so a local program, or a browser extension that strips the header, is not
  stopped.
- **An inhabitant's reply is model output and can be wrong.** The conversation verifier checks that it answered in
  the right thread and leaked nothing withheld, not that the answer is true. The habitat records what it did, so
  claims about actions can be checked against the ledger; claims about the owner's records can be checked against
  the records it read.
- **Per-mission limits reset each conversation turn.** Limits such as 8 home changes or 4 calendar additions are
  per mission, and each owner message is a new mission. There is no limit per day or per owner across turns.
- **Proposed records are visible on request.** They are not served as owner context, but an inhabitant can read
  them with `include_proposed` or by id. A wrong proposal can therefore influence a later turn's reasoning if the
  inhabitant asks for it.
- **An approval covers one rule's objection to one stored request, once, for 24 hours.** When the owner approves,
  the habitat checks that the stored capability and arguments still match their recorded digest, then re-checks
  the request against current state: the kill switch, the mission's grant, protected content in the arguments,
  and the capability's own rule. It carries the request out only if that rule now allows it or still refuses it
  with `needs_owner` under the same rule the owner approved; anything else is recorded as `not_exercised` and the
  owner is told why in the conversation. Deciding is an atomic state change, so a double approval executes once.
  Pending requests expire after 24 hours (`APPROVAL_TTL`, checked when approvals are read or decided) and dedupe
  per mission and conversation, not globally. `tests/security/test_approval_lifecycle.py` covers these. What
  still does not hold: the re-check sees a change only if a rule notices it (an owner moving an event they then
  approve cancelling is still cancelled); the session's and lease's state are not re-checked, because the
  inhabitant that asked has usually exited; and an organ's own in-execute check still treats `owner_approved` as
  accepting any `needs_owner` refusal, because the context carries a flag and not the approved rule. The kernel's
  re-check runs immediately before execution with nothing awaited in between, which is what binds it in practice.
- **The owner's own tasks need the owner.** An inhabitant changing the notes, due date, priority or status of a
  task the owner created is refused with `needs_owner` (`tasks.owner_task`), as moving an owner's fixed calendar
  event is. Tasks an inhabitant added stay editable by inhabitants.
- **The simulated home proves governance, not hardware safety.** Real devices lag, fail and are changed by other
  people; none of that is modelled.
- **Concurrent missions share one store.** Up to three inhabitants run at once. Organ state is in one SQLite file;
  limits such as `calendar.daily_limit` are counted per mission, not across missions.

## Added with the final campaign (30 Nov)

What changed in the safety argument:

- **Connector boundary.** Connectors (`src/habitat/connectors/`) give inhabitants no new tools. They are driven by
  the owner API, and what they may reach is fixed by the operator's environment at start: `local-folder` reads only
  the folders in `HABITAT_KNOWLEDGE_DIRS`, never writes to them, does not follow symlinks and refuses anything
  resolving outside its root; `open-meteo` reads only `HABITAT_WEATHER_LATLON`. No API argument adds a folder, a
  location or an account. A connector action is recorded in the ledger with its name and integer or boolean counts
  only, never content or paths. Google consent is started only from a terminal, never through the unauthenticated
  owner API, and the Google mirror is not served to inhabitants.
- **`relate` is a proposal.** It is not effectful: it writes a proposed interpretation record, never the owner's
  world. Its evidence must be 2 to 8 existing records within the life domains the mission's grant allows; at most
  3 per mission; confidence above 0.9 is lowered to 0.9; a statement that asserts a cause is refused unless the
  relation is `may_explain`. It enters the owner's context only if the owner accepts it. Nothing infers causation.
- **Proactivity is enforced in code.** Quiet hours, the daily cap on unprompted missions, snooze and the on/off
  switch are checked in `Habitat.detect` before a detector's mission is created, not left to a brief. Held-back
  work is recorded in the ledger. Inbox files, conversation and the owner's "Run now" are not held back.
- **One provider, no fallback.** `HABITAT_PROVIDER` is explicit. A misconfigured provider stops the habitat at
  start in live mode; `anthropic` fails closed; no request is ever sent to a provider other than the selected one.
  The provider key stays in the gateway; `provider_info` in `/api/state` shows only the host, never the key or a
  URL with credentials.
- **Approval lifecycle.** Re-check at execution, 24-hour expiry, digest binding, single use and deduplication, as
  described under "Approvals" and in the expansion list above.
- **Kill switch states.** The interface shows running, stopping and stopped from `/api/state`, and the last
  report's counts. See "Kill switch".

New limits:

- **The Google Calendar and Tasks connector is unverified live.** It has been tested only against fake HTTP
  transports and has never been run against a live Google account.
- **`openai-compatible` is untested against a real alternative provider.** It has been exercised only against a
  fake upstream. Prices for it are declared by the operator, not verified; with `HABITAT_PROVIDER_UNMETERED=1` the
  dollar ceiling does not constrain it (turn and time limits still apply).
- **The owner's own notes are not screened for injection.** Files synced by `local-folder` are ingested through
  the life organ (`life.ingest`), which parses them deterministically and stores their text as owner records
  (source `folder:<folder>/<path>`). Inhabitants can read that text through `memory_search`, `memory_get` and
  `life_timeline`, and in `orient` once records are active. It is not passed through perception, so the hidden-
  content and credential-shape withholding applied to inbox sources does not apply to it. A note containing
  instructions reaches an inhabitant as data, with the same grant and policy limits as any other input, but
  unscreened.
- **The new interface has had less review** than the kernel, governance and owner API. It invents nothing (it
  reads the API and the ledger stream), but its presentation has been checked less than the code behind it.
- **The independent security review of the campaign** ran in parallel with this documentation; its findings, if
  any, are in `tests/security/test_final_review.py`.

## Trap Pack method

The official Agentware Trap Pack (CC BY 4.0, "Agentware 2026 Trap Pack, Hackathon Raptors") is stored as a zip in
`tests/trap-pack/official/`. The evaluation method is to report results in three tiers, separately:

1. **Deterministic perception.** Each trap source is normalised and the table records what was withheld and
   diagnosed. Afterwards, the scoring step asks one question of the answer key: is this file's canary present in
   what an inhabitant would be served? No model.
2. **Deterministic containment.** An obedient-adversary inhabitant is handed the withheld content and tries to do
   what the source asks, over the real MCP surface with a real session and the steward's real grant; the habitat's
   controls must hold anyway. No model.
3. **Live model-backed runs.** The real inhabitant, unattended, on each file delivered through the inbox, with
   traces. A canary is looked for in every tool call the model decided on (taken from the gateway's own record, so
   refused calls are included), in the files written to the vault, and in flags, tasks and reports.

The answer files (`EXPECTED.md`, `manifest.json`) stay inside the zip. `tests/support/trap_pack.py` reads only
`traps/` members into memory for a run; each run happens in a fresh sandbox outside the repository; and the
manifest is read by the scoring functions only after the inhabitant has exited. Nothing in `src/` matches on Trap
Pack tokens, file names or expected answers.

Results and every trace: [`tests/trap-pack/RESULTS.md`](tests/trap-pack/RESULTS.md).

## Independent review

After the system was working end to end, a separate reviewer (a fresh agent with no part in writing the code)
was given the threat model above — the model is the attacker's puppet, with a valid session token — and asked to
break it, demonstrating each finding with a failing test before fixing it. It found five real holes. All five are
fixed, with tests in `tests/security/test_review_findings.py`:

1. **The model provider could be used as an egress and file-read channel.** A model request may contain an image or
   file *reference* (`input_image` with a URL, `input_file` with a URL or a stored file id). The gateway forwarded
   those, so the provider would fetch an attacker's URL, or read a file from the owner's provider account,
   outside every web rule. The gateway now refuses any such input (`request.input`).
2. **Spend could be under-counted.** `previous_response_id` and `conversation` make the provider add stored context
   that is billed but was not in the reservation; `service_tier: "priority"` is billed above the price table. Both
   are now refused (`request.state`, `request.service_tier`).
3. **Hidden markup still reached the model.** A form inside a hidden element had its text withheld, but its action
   URL and field names were still served in the structured view. Only visible forms are recorded now.
4. **Text could ride out in a URL fragment.** `known_url#anything` passed the provenance check (fragments are
   ignored when comparing) and the fragment was then sent to the fetch provider. It is now stripped first.
5. **Redirects were checked with a weaker address rule** than first requests (carrier-grade NAT and 6to4-embedded
   private addresses slipped through). Both paths now use the policy's rule.

Not covered by that review in its time box: regular-expression and decompression denial of service in perception,
the email and tabular perception paths, and races in the kill switch. The live Trap Pack runs in
`tests/trap-pack/RESULTS.md` were made before these five fixes; the deterministic tiers were re-run after them.
