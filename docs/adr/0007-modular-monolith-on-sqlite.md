# 0007. Modular monolith on SQLite

Status: accepted

## Context

A hackathon build has to run on a judge's laptop in minutes, offline, on macOS, Linux and Windows. It should also
be rebuildable later without unpicking hidden coupling.

## Decision

One Python process, one SQLite file (`.habitat/habitat.db`), one port. Packages under `src/habitat/` share only the
types and protocols in `habitat.contracts`; a package may import `habitat.contracts`, `habitat.store` and
`habitat.config`, never another package's internals. `habitat.app` is the composition root: it builds each package
through one public factory and wires them into a `Habitat` (`habitat.kernel`). The MCP surface and the supervisor
depend on that `Habitat` object. The spend ledger is a deliberate exception to "one file": it lives in its own
machine-global SQLite file so the spending ceiling survives resets.

## Consequences

- Setup is `pip install` and one command; there is no service to provision.
- A package can be replaced behind its contract (for example, a different ledger store) without touching others.
- SQLite serialises writes. That is adequate for one owner and sequential missions, not for many concurrent ones.
- The contracts are the coordination point: changing one affects every package that uses it.
