# Architecture

One page. Details are in the linked documents.

## Shape

One Python process (`habitat serve`) owns one SQLite file and serves, on one port: the MCP surface (`/mcp`), the
inference gateway (`/v1`), the owner's interface (`/`, with the earlier one at `/classic`), the activity monitor
(`/activity`), the event stream and
owner API (`/events`, `/api/*`), and the supervisor loop. The supervisor perceives the inbox, runs the
responsibilities' detectors every 20 seconds (unless `HABITAT_PROACTIVE=0`), and summons inhabitants for pending
missions, up to three at once, conversation turns first. Inhabitants are separate short-lived processes with two
channels into the habitat: MCP for action, the gateway for thought
([ADR 0002](adr/0002-two-channel-inhabitant-contract.md)).

Work comes into existence in three deterministic ways: a file in the inbox, an owner message, or a detector hit
([ADR 0010](adr/0010-work-begins-deterministically-inbox-message-detector.md)). Every one becomes a mission, and
every mission is handled the same way.

The kernel analogy:

| Operating system | Habitat |
| --- | --- |
| Process table | Inhabitant sessions (`habitat.governance` sessions) |
| Filesystem | Typed memory records (`habitat.memory`), organ state (`habitat.life`, `habitat.organs.*`) and the vault, reached only through capabilities |
| Device drivers | Organs, attached at start-up, each bringing capabilities with their own rules ([ADR 0008](adr/0008-organs-attach-without-touching-the-core.md)) |
| System-call surface | The tool registry, shown per grant over MCP and routed through `Habitat.invoke` (`habitat.kernel`) |
| Permissions | Grants, policy and owner approvals (`habitat.missions`, `habitat.governance`, `habitat.approvals`) |
| Journal | The append-only ledger (`habitat.ledger`) |
| Scheduler | Responsibilities, triggers, missions and leases (`habitat.missions`, `habitat.kernel`), run by the supervisor (`habitat.inhabitants`) |
| Terminal | The conversation store (`habitat.conversation`) and the owner API (`habitat.api`) |

## Package dependency rule

```mermaid
flowchart TB
    root["habitat.app (composition root)<br/>habitat.cli"]
    owner["habitat.api (owner API)"]
    kernel["habitat.kernel (Habitat)<br/>habitat.approvals"]
    face["habitat.surface, habitat.inhabitants"]
    pkgs["Packages: ledger, missions, memory, perception, governance,<br/>gateway, capabilities, web, console, world, conversation"]
    organs["Organs: habitat.life, habitat.organs.calendar,<br/>habitat.organs.tasks, habitat.organs.home"]
    resp["habitat.responsibilities.*<br/>(vault_steward, companion, morning_briefing, wellbeing_checkin, reflection)"]
    ext["Extensions: habitat.insight, habitat.connectors,<br/>habitat.preferences (optional)"]
    base["habitat.contracts, habitat.store, habitat.config"]
    root --> kernel
    root --> owner
    root --> face
    root --> pkgs
    root --> organs
    root --> resp
    root --> ext
    ext --> base
    owner --> kernel
    face --> kernel
    kernel --> base
    pkgs --> base
    organs --> base
    resp --> base
```

Packages, organs and responsibilities import only `habitat.contracts`, `habitat.store` and `habitat.config`, never
each other. Each exposes a public factory (`create_calendar`, `create_tasks`, `create_home`, `create_life`,
`create_conversations`, and those listed in `CLAUDE.md`), and `habitat.app` wires them together: it builds the
`Habitat`, calls `attach` for each organ and registers each responsibility. `habitat.surface`,
`habitat.inhabitants` and `habitat.api` depend on the `Habitat` object from `habitat.kernel`. `habitat.approvals`
is a small store the kernel owns. See [ADR 0007](adr/0007-modular-monolith-on-sqlite.md).

### Extensions and optional responsibilities

`habitat.app` also loads optional packages named in two tuples:

- `EXTENSIONS = ("habitat.insight", "habitat.connectors", "habitat.preferences")`. Each may define
  `attach(habitat)` (add capabilities, stores or connectors) and `create_routes(habitat)` (owner API routes under
  `/api/`). `habitat.insight` adds the `relate` capability and `/api/graph`, `/api/relationships`;
  `habitat.connectors` adds the connections registry and `/api/connections`; `habitat.preferences` adds the
  proactivity gate that `Habitat.detect` consults and `/api/settings`.
- `OPTIONAL_RESPONSIBILITIES = ("reflection",)`, registered alongside the four built-in responsibilities.

A package that is not present is skipped; one that is present but fails to import its own dependencies is an
error, not silently skipped. Nothing in the kernel, the surface or the policy engine depends on any of them.
`habitat.connectors` in turn loads `habitat.google_connect` if present (experimental, read-only, never run
against a live Google account). The gateway selects its upstream through `habitat.gateway.providers`
(`HABITAT_PROVIDER`, [ADR 0013](adr/0013-inference-providers.md)), with no fallback between providers.

## One action, end to end

`Habitat.invoke(token, tool, args)`: authenticate the session, check the tool exists in the registry, record
`capability.requested` (argument names and sizes only), ask policy (common checks, then the tool's own rule),
renew the lease, record `capability.started`, run the work as a tracked cancellable call, record the receipt in
`capability.completed`, `failed` or `cancelled`, return the result. A denial records `capability.denied` with the
rule id and returns the reason to the inhabitant; if the denial is marked `needs_owner` and the tool is an organ
capability, the habitat also records an approval request
([ADR 0011](adr/0011-approvals-only-the-owner-widens-authority-and-the-habitat-executes.md)).

## One conversation turn

`Habitat.owner_says` stores the message and creates a `companion` mission with the thread in its context. The
supervisor summons the runtime the owner chose (or the next in rotation); it orients, acts, answers with `say`,
reports and exits; `settle` verifies the result
([ADR 0009](adr/0009-conversation-is-habitat-state-a-turn-is-a-mission.md)). The sequence diagram is in
[AGENT.md](../AGENT.md#a-conversation-turn).

## Further reading

- [README.md](../README.md): what it does and how to run it.
- [AGENT.md](../AGENT.md): the jobs, tools, organs, grants, models, runtimes.
- [SAFETY.md](../SAFETY.md): what is enforced, where, and the known limits.
- [API.md](API.md): the owner API.
- [VISION-GAP.md](VISION-GAP.md): how far this is from what it set out to be.
- [GLOSSARY.md](../GLOSSARY.md): vocabulary.
- [adr/](adr/): decisions 0001 to 0012.
