# Owner API

The HTTP API the owner's interface uses. Served by the habitat on `127.0.0.1` alongside the MCP surface and the
inference gateway. It is the *owner's* side of the habitat: an inhabitant can only use MCP tools and the gateway,
and `web_fetch` refuses loopback and private addresses. The API is unauthenticated; state-changing requests that
carry a cross-site browser `Origin` (or a non-loopback `Host`) are refused with 403, so a page the owner opens
cannot drive it from their browser. Any local process can still call it. JSON in, JSON out. Times are ISO 8601 UTC.

Everything the interface shows is one of: habitat state read through these endpoints, or ledger events from the
stream. The interface invents nothing.

## Live stream and audit (existing)

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/events?after=<seq>` | Server-sent events, one ledger `Event` per message (`id` = `seq`). Replays from `after`, then live. |
| GET | `/api/events?mission_id=&after=&limit=` | Ledger events as a JSON list. |
| GET | `/api/state` | See below. |
| POST | `/api/kill` | Body `{"reason": str?}`. Returns the kill report. |
| POST | `/api/kill/reset` | Re-arms. |

`GET /api/state`:

```json
{
  "mode": "live | offline-demo | replay",
  "labels": ["honesty banners, always shown"],
  "owner": {"name": "Odile Pemberthy", "profile": "researcher", "synthetic": true},
  "provider": "openai | none", "model": "gpt-6.2-sol",
  "runtimes": ["openai-agents", "reference", "pydantic-ai"],
  "conversation_runtime": "rotate | openai-agents | reference | pydantic-ai | scripted",
  "spend": {"spent_usd": 2.48, "ceiling_usd": 27.0, "this_habitat_usd": 0.31},
  "kill": {"engaged": false, "state": "running | stopping | stopped", "since": "ISO time | null",
           "reason": "str | null (null while running)",
           "last": {"at": "...", "reason": "...", "duration_ms": 31,
                    "counts": {"sessions_revoked": 2, "calls_cancelled": 1, "processes_terminated": 2, "missions_released": 2}} },
  "provider_info": {"name": "openai | openai-compatible | anthropic | none", "dialect": "...", "base_url_host": "host only",
                    "models": ["..."], "metered": true, "prices_source": "...",
                    "credential": "configured | missing | not required", "note": "..."},
  "in_flight": [{"call_id": "...", "kind": "capability | inference", "name": "...", "session_id": "...", "mission_id": "...", "started_at": "..."}],
  "web": "chain | fixture", "vault": "path", "prices_source": "..."
}
```

`kill.last` is the most recent kill report, as counts of the four lists the kill switch records
(`src/habitat/kernel.py`, `_kill_view`); it is `null` if the switch has never completed. No other category (for
example "not sent" or "completed") is recorded or shown. `provider_info` comes from `describe_provider`
(`src/habitat/gateway/providers.py`) and never contains the key or a full URL; when the provider is misconfigured,
`note` carries the configuration error.

## Conversation

A conversation is habitat state. Posting a message records it and creates a mission; the habitat summons an
inhabitant for that turn, which answers with the `say` tool. The reply arrives as a new message in the thread
(watch `conversation.inhabitant_said` on the stream, or re-fetch the thread). A turn typically takes 5–30 seconds.

| Method | Path | Body / result |
| --- | --- | --- |
| GET | `/api/threads` | `[{id, title, kind: "conversation" | "notices", created_at, updated_at, last: Message?}]`, newest first. The `notices` thread holds things inhabitants said on their own initiative. |
| POST | `/api/threads` | `{title?: str}` → `Thread` |
| GET | `/api/threads/{id}` | `{thread: Thread, messages: [Message]}` oldest first |
| POST | `/api/threads/{id}/messages` | `{text: str}` → `{message: Message, mission_id: str}` |
| POST | `/api/conversation/runtime` | `{runtime: "rotate" | <runtime name>}` — which runtime answers next. `rotate` changes runtime every turn. |

`Message`: `{id, thread_id, role: "owner" | "inhabitant" | "habitat", text, mission_id, session_id, runtime, ts}`.
For an inhabitant message, `runtime` and `session_id` say who was inhabiting when it was said. While a turn is in
progress, the mission's events (`mission_id`) on the stream show what the inhabitant is doing: tool calls, policy
decisions, model calls.

## Understanding (memory)

| Method | Path | Body / result |
| --- | --- | --- |
| GET | `/api/memory/domains` | `[{domain, count, proposed, latest}]` |
| GET | `/api/memory?domain=&kind=&status=&q=&since=&until=&limit=` | `[MemoryRecord]`, newest first. `status` defaults to `active,proposed`. |
| GET | `/api/memory/{id}` | `MemoryRecord` |
| POST | `/api/memory` | Owner states something directly: `{domain, subject, statement, kind?: "self_report"}` → `MemoryRecord` (source `owner`, active). |
| POST | `/api/memory/{id}/accept` | A proposed interpretation becomes active. |
| POST | `/api/memory/{id}/reject` | It is retracted (kept in history). |
| POST | `/api/memory/{id}/retract` | Owner withdraws any record (kept in history, never served again). |
| POST | `/api/ingest` | `{filename: str, content: str}` — a personal record file (journal entry, sleep export, …) is ingested deterministically into typed records. → `{added: int, records: [id], diagnostics: [str]}` |

`MemoryRecord`: `{id, kind: "observation" | "self_report" | "source" | "interpretation" | "outcome", domain,
occurred_at, subject, statement, source, evidence_refs, confidence, status: "active" | "proposed" | "superseded" |
"retracted", tags, valid_from, valid_to, superseded_by, created_at}`.

The five kinds are different things and must look different: an *observation* is evidence, a *self_report* is what
the owner said about themselves, an *interpretation* is somebody's hypothesis (an inhabitant's proposals arrive as
`proposed` and are not part of the owner's context until accepted), an *outcome* is a verified result.

## World (organs)

| Method | Path | Body / result |
| --- | --- | --- |
| GET | `/api/world` | `{organs: [{name, title, description, simulated, state: {...}, owner_actions: {action: {description, args}}}]}` |
| POST | `/api/world/{organ}/{action}` | Owner acts directly, body = args → changed state |

Organs and their `state` (each emits `world.changed` on the stream when anything changes):

- `calendar` — `{events: [{id, title, start, end, location, notes, flexible: bool, created_by: "owner" | "inhabitant:<session>", status: "confirmed" | "cancelled"}], horizon_days}`
- `tasks` — `{tasks: [{id, title, notes, due, status: "open" | "done" | "dropped", priority, created_by, created_at, updated_at}]}`
- `home` — **simulated**: `{simulated: true, rooms: [{name, devices: [{id, kind: "light" | "thermostat" | "blind" | "speaker" | "lock" | "sensor", name, state: {...}, controllable_by_inhabitants: bool}]}], readings: {...}}`
- `vault` — `{path, notes: int, recent: [{path, title, committed_at, by}]}`

## Capabilities, responsibilities, authority

| Method | Path | Result |
| --- | --- | --- |
| GET | `/api/capabilities` | `[{name, domain, description, effectful, simulated, input_schema, granted_to: [responsibility names]}]` |
| GET | `/api/responsibilities` | `[{name, description, triggers: ["inbox" | "conversation" | "detect"], interactive, grant: Grant, enabled, missions: {pending, claimed, completed, failed, blocked}, last_fired}]` |
| POST | `/api/responsibilities/{name}/enabled` | `{enabled: bool}` — a disabled responsibility creates no missions. |
| POST | `/api/responsibilities/{name}/run` | Ask the habitat to evaluate this responsibility's triggers now. → `{created: [mission_id]}` |
| GET | `/api/missions?limit=&state=` | `[Mission]`, newest first |
| GET | `/api/approvals?state=` | `[Approval]` (see below); `state` filters, for example `pending` |
| POST | `/api/approvals/{id}/approve` · `/deny` | The owner's decision → the updated `Approval`. An approval permits that exact request, once. 404 if there is no such approval. |

`Grant`: `{capabilities: [tool names], vault_write_prefixes, allow_overwrite, web_search, web_fetch, budget: {max_turns, max_seconds, max_cost_usd, max_attempts}, limits: {organ: {...}}}`.

An approval is how authority is widened, and only the owner can do it. When policy refuses a request with
`needs_owner`, the habitat records `approval.requested`. If the owner approves, that exact request (same
capability, same arguments) is carried out once by the habitat itself (no inhabitant is involved), and a short
habitat notice in the conversation says so. The notice names the capability and the approval id only; the full
arguments are in the approval record (`args`), which is what the approval card shows.

`Approval`: `{id, mission_id, session_id, thread_id, capability, args, args_preview, args_digest, rule, reason,
state, requested_at, expires_at, decided_at, outcome, summary, why_refused, requested_by: {session, runtime}}`.
`summary` is a plain-language description of the request; `why_refused` is the policy reason; `args_digest` is a
digest of the capability and its exact arguments; `expires_at` is 24 hours after `requested_at`
(`APPROVAL_TTL` in `src/habitat/approvals.py`).

`state` is one of:

- `pending`: waiting for the owner. The same request (same arguments and rule, same mission and thread) is not
  recorded twice while one is pending.
- `granted`: approved; the habitat is about to re-check and carry it out.
- `denied`: refused by the owner.
- `used`: carried out once; `outcome` says what happened.
- `expired`: the owner did not decide within 24 hours. It can no longer be approved.
- `not_exercised`: approved, but the re-check at execution blocked it, so nothing was done; `outcome` says why
  (for example the kill switch is engaged, the stored arguments no longer match the digest, the grant no longer
  includes the capability, or policy now refuses it under a different rule).

On approval the habitat re-evaluates policy against current state and executes only if the request is now allowed
or is still refused by the same rule the owner approved. Approval is single use, including under concurrent
requests (`tests/security/test_approval_lifecycle.py`).

## Relationships and the graph (extension `habitat.insight`)

A relationship is an interpretation record (`kind: "interpretation"`) whose `evidence_refs` name other records. It
is a hypothesis, not a fact.

| Method | Path | Body / result |
| --- | --- | --- |
| GET | `/api/graph?status=&focus=&limit=` | `{nodes, edges, relationships, diagnostics}`. `status` defaults to `active,proposed`; `limit` defaults to 200; `focus` is a record id. Each relationship: `{id, relation, statement, significance, status, source, confidence, evidence: [record ids], created_at}`. Edges: `{id, from, to, role: "evidence"}`. |
| POST | `/api/relationships` | The owner records a connection: `{evidence: [1 to 8 record ids], relation, statement, significance?}` → 201 and the relationship. Source `owner`, active at once. 400 on malformed input or unknown records. |

`relation` is one of `co_occurs`, `precedes`, `echoes`, `contrasts`, `revises`, `supports`, `may_explain`
(seeded interpretations appear in the graph with `interprets`). An inhabitant proposes relationships with the
`relate` capability: 2 to 8 records within the life domains its grant allows, at most 3 per mission, confidence
lowered to 0.9 if higher, and a statement that asserts a cause is refused unless the relation is `may_explain`.
They arrive `proposed`; the owner uses `POST /api/memory/{id}/accept`, `/reject` or `/retract`.

## Connections (extension `habitat.connectors`)

See [`CONNECTORS.md`](CONNECTORS.md).

| Method | Path | Body / result |
| --- | --- | --- |
| GET | `/api/connections` | `[Connection]` |
| POST | `/api/connections/{name}/{action}` | Body = the action's args (a JSON object) → `{connection: Connection, result}`. 404 for an unknown connection; 400 for an unknown action or bad args; 500 with `connection` if the action failed. The ledger records the connector, the action and integer or boolean counts only. |

`Connection`: `{name, title, territory, status: "connected" | "available" | "experimental" | "simulated" |
"planned" | "error", access, summary, detail: {...}, requires: [str], last_sync, simulated, actions: [{name, label,
args: [{name, label, type, required}], destructive}]}`. A planned connection has no actions. No action argument can
add a folder, a location or an account: those come only from the operator's environment at start, and Google
consent is started only from a terminal ([`GOOGLE.md`](GOOGLE.md)).

## Settings (extension `habitat.preferences`)

| Method | Path | Body / result |
| --- | --- | --- |
| GET | `/api/settings` | `{proactivity: {enabled, quiet_hours: {start, end}, max_unprompted_per_day, snooze_until, today: {unprompted, remaining, quiet_now, blocked_by}}}` |
| POST | `/api/settings/proactivity` | Any subset of `{enabled: bool, quiet_hours: {start?: "HH:MM", end?: "HH:MM"}, max_unprompted_per_day: 0..24, snooze_until: ISO time | null}` → the same shape as GET. 400 on unknown or malformed settings. |

Defaults: enabled, quiet hours 22:00 to 07:00 local time, at most 3 unprompted missions per day, no snooze. They
are enforced in `Habitat.detect` (missions a detector would create on its own); held-back work is recorded in the
ledger with the reason. Inbox files and conversation are never held back, and `POST /api/responsibilities/{name}/run`
("Run now") is the owner asking, so these preferences do not hold it back (a disabled responsibility is still
skipped).
