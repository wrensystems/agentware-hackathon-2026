# 0013. Inference providers are explicit, and runtime independence is not provider independence

Status: accepted

## Context

Two different things are easy to conflate:

- **Runtime independence**: which program runs the inhabitant's loop. Three runtimes already work against the
  habitat (the OpenAI Agents SDK, a framework-free reference loop, PydanticAI), and a mission can be resumed by a
  different runtime. Every one of them speaks the same wire dialect, the OpenAI Responses API, to the habitat's
  gateway, with its session token as the API key.
- **Provider independence**: where the gateway sends that thought. Until now the gateway's upstream was hard-wired
  to OpenAI. Swapping runtimes never changed the model vendor; all three runtimes thought through OpenAI.

The gateway's guarantees (central credential custody, function tools only, model allow-list, output caps, the
input and state rules, reserving the worst case before forwarding, settling from reported usage, cancellation on
kill, audit events) must not depend on which provider is selected.

## Decision

The gateway forwards through an explicit `Provider` (`habitat.gateway.providers`): a name, a base URL, the name of
the env var that holds the credential (the credential itself is never logged, put in an event, or returned by
`describe_provider`), a wire dialect, a model allow-list, a price table or `unmetered_local`, and provider-specific
request validation hooks that run after the shared policing.

Selection is explicit, by `HABITAT_PROVIDER`:

| Provider | State | Configuration |
| --- | --- | --- |
| `openai` | Implemented, **live-qualified**. Behaviour and defaults identical to the gateway before this ADR (the existing gateway tests pass unchanged). | `OPENAI_API_KEY`, `HABITAT_OPENAI_BASE_URL` |
| `openai-compatible` | Implemented, **tested only against a fake upstream transport**. Never run against a real alternative provider or a local model server. | `HABITAT_PROVIDER_BASE_URL` (Responses dialect), `HABITAT_PROVIDER_MODELS` (the allow-list; must contain `HABITAT_MODEL`), `HABITAT_PROVIDER_API_KEY_ENV` (names the env var holding the key; omit for a keyless local server), and either `HABITAT_PROVIDER_PRICE_IN` / `_CACHED` / `_OUT` (US dollars per million tokens, declared by the operator) or `HABITAT_PROVIDER_UNMETERED=1` |
| `anthropic` | **Declared, not implemented.** Selecting it fails closed. | none |
| `none` | No inference; every model call is refused. | none |

The default is unchanged from before: `openai` when `OPENAI_API_KEY` is set, otherwise `none`.

`resolve_provider(settings)` returns the provider or raises `ProviderConfigError` with a clear message for any
misconfiguration: missing or non-http base URL, credentials embedded in the URL, empty allow-list, the session
model not on the allow-list, a named key variable that is empty, missing or negative prices, or both prices and
unmetered. A price is never guessed. The start-up path should call it so the habitat refuses to start; the gateway
also resolves the provider on every request and refuses with `provider.unconfigured` (403) if it is unavailable.

Every reservation, settlement and abort event carries `provider`. For an unmetered provider the events also carry
`metered: false` and a `metering` label ("unmetered local inference"), and the cost is recorded as 0.

### Unmetered inference and the budget

An unmetered provider reserves and settles $0. **The dollar ceiling (global and per mission) does not constrain
unmetered inference.** Turn limits (`budget.turns`), mission time limits, leases and the kill switch still apply.
This is the operator's declaration, not something the habitat verifies: if an "unmetered" endpoint in fact bills,
the habitat will not see that spend.

### Declared prices

Prices for `openai-compatible` are whatever the operator declares; the habitat does not verify them. The ceiling
is only as accurate as the declaration. `describe_provider` reports `prices_source` so the interface can say so.

### What Anthropic support would require

Inhabitant runtimes speak the Responses dialect. Anthropic's API is the Messages dialect: different request shape
(system prompt, content blocks), different tool-call and tool-result items, different usage fields, different
error shapes, and its own hosted tools that the function-tools-only rule would have to be re-expressed for. Support
needs a translation layer in the gateway (Responses request to Messages request, Messages response to Responses
response, usage mapping for settlement, refusal mapping), with the policing applied before translation and the
attestation applied to the translated tool list. That layer does not exist. A half-working translator would
silently weaken guarantees that today are tested, so selecting `anthropic` fails closed instead.

### Why there is no fallback

There is no fallback between providers, ever. If the selected provider is misconfigured or unreachable, the gateway
refuses (`provider.unconfigured` or `upstream.unreachable`); it never retries on another provider. Reasons:

- **Credential custody.** A fallback would send a request intended for one party, and possibly that party's key,
  to another. Each provider gets only its own key.
- **Data egress.** The owner's context is sent to whoever the operator chose, and no one else.
- **Accounting.** Reservations are priced against the selected provider's table; a silent reroute would settle
  against the wrong prices, or against none.
- **Honesty.** The audit trail says which provider thought; a fallback would make that a guess.

Tests prove a request is never forwarded to a different provider: a misconfigured `openai-compatible` selection
with a valid OpenAI key configured sends nothing upstream, and an unreachable `openai-compatible` endpoint
produces exactly one attempt, to its own host.

## Consequences

- `describe_provider(settings)` gives the interface `{name, dialect, base_url_host, models, metered,
  prices_source, credential: configured|missing|not required, note}`, never the key or full URL.
- Adding a provider that speaks the Responses dialect is configuration; adding one that does not is a translation
  layer and a new ADR.
- Provider independence is claimed only as far as it is tested: OpenAI live, `openai-compatible` against a fake
  upstream. No claim is made that any particular local server or third-party endpoint is Responses-compatible
  enough for the runtimes (for example, encrypted reasoning items or tool-choice forms may differ).
