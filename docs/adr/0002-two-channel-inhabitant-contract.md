# 0002. Two-channel inhabitant contract

Status: accepted

## Context

If an agent runtime holds a provider API key and its own tools, the habitat can govern its actions only partly: it
cannot see or stop the model calls, cannot attribute their cost, and cannot know which tools the model was offered.

## Decision

An inhabitant gets exactly two channels, both owned by the habitat and both authenticated with one per-session
bearer token:

- **Action:** the habitat's MCP server (`/mcp`), twelve tools, each call passed to `Habitat.invoke`.
- **Thought:** the habitat's OpenAI-compatible inference gateway (`/v1/responses`). The runtime uses its session
  token as the API key. The gateway polices the request, checks the declared tool names against the grant,
  reserves worst-case cost, forwards with the real key and settles.

The process environment contains the two URLs, the token, the model id, reasoning effort and turn limit, plus a
short allow-list of host variables (`inhabitant_env` in `src/habitat/inhabitants/supervisor.py`). No provider key.

## Consequences

- Revoking a token stops both action and thought at once; the kill switch can cancel model calls as well as tool
  calls.
- Cost is measured by the habitat from provider-reported usage, not reported by the runtime.
- Any runtime that can speak MCP and the OpenAI Responses API can inhabit. Runtimes that need another provider's
  API, streaming, or hosted tools cannot without gateway changes.
- The gateway is on the critical path of every model call and must track provider API changes.
