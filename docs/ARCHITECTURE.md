# Architecture

One page. Details are in the linked documents.

## Shape

One Python process (`habitat serve`) owns one SQLite file and serves, on one port: the MCP surface (`/mcp`), the
inference gateway (`/v1`), the owner's console (`/`, `/events`, `/api/*`), and the supervisor loop that perceives
the inbox and summons inhabitants. Inhabitants are separate short-lived processes with two channels into the
habitat: MCP for action, the gateway for thought ([ADR 0002](adr/0002-two-channel-inhabitant-contract.md)).

The kernel analogy:

| Operating system | Habitat |
| --- | --- |
| Process table | Inhabitant sessions (`habitat.governance` sessions) |
| Filesystem | Typed memory records (`habitat.memory`) and the vault, reached only through capabilities |
| System-call surface | The twelve MCP tools, all routed through `Habitat.invoke` (`habitat.kernel`) |
| Permissions | Grants and policy (`habitat.missions`, `habitat.governance`) |
| Journal | The append-only ledger (`habitat.ledger`) |
| Scheduler | Responsibilities, missions and leases (`habitat.missions`), run by the supervisor (`habitat.inhabitants`) |

## Package dependency rule

```mermaid
flowchart TB
    root["habitat.app (composition root)<br/>habitat.cli"]
    kernel["habitat.kernel (Habitat)"]
    face["habitat.surface, habitat.inhabitants"]
    pkgs["Packages: ledger, missions, memory, perception, governance,<br/>gateway, capabilities, web, console, world, responsibilities"]
    base["habitat.contracts, habitat.store, habitat.config"]
    root --> kernel
    root --> face
    root --> pkgs
    face --> kernel
    kernel --> base
    pkgs --> base
```

Packages import only `habitat.contracts`, `habitat.store` and `habitat.config`, never each other. Each exposes one
public factory, and `habitat.app` wires them together. `habitat.surface` and `habitat.inhabitants` depend on the
`Habitat` object from `habitat.kernel`. See [ADR 0007](adr/0007-modular-monolith-on-sqlite.md).

## One action, end to end

`Habitat.invoke(token, tool, args)`: authenticate the session, record `capability.requested` (argument names and
sizes only), ask policy, renew the lease, record `capability.started`, run the work as a tracked cancellable call,
record the receipt in `capability.completed`, `failed` or `cancelled`, return the result. A denial records
`capability.denied` with the rule id and returns the reason to the inhabitant.

## Further reading

- [README.md](../README.md): what it does and how to run it.
- [AGENT.md](../AGENT.md): the job, tools, grant, models, runtimes.
- [SAFETY.md](../SAFETY.md): what is enforced, where, and the known limits.
- [GLOSSARY.md](../GLOSSARY.md): vocabulary.
- [adr/](adr/): decisions 0001 to 0007.
