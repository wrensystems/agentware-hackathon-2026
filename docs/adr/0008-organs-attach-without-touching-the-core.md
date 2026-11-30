# 0008. Organs attach without touching the core

Status: accepted

## Context

At the milestone the MCP surface declared twelve fixed tools and policy refused anything else. Each new territory
would have meant editing the surface, policy and kernel: the safety boundary.

## Decision

A territory of the owner's world is an *organ* (`src/habitat/contracts/world.py`): it supplies inspectable
`state()`, capabilities, owner actions and a `simulated` flag. Each capability carries its own pure policy `rule`.
`Habitat.attach` registers the capabilities; `HabitatPolicy.register` records the rule. The common checks (kill
switch, session, lease, grant, protected text in every string argument) always run first, and `register` refuses
the original twelve names, so an organ can add restrictions but cannot remove these. The surface lists each session
exactly the tools its mission's grant names (`Habitat.tools_for`). Capabilities re-check their rule in `execute`.

## Consequences

- Four organs (life, calendar, tasks, home) were added with no organ-specific code in the kernel, surface or policy.
- An organ's rule is the organ's responsibility. A wrong rule is a wrong boundary; the core cannot detect it.
- Approvals only apply to registered capabilities, not to the original twelve
  ([ADR 0011](0011-approvals-only-the-owner-widens-authority-and-the-habitat-executes.md)).
- A grant naming a tool from a missing organ is narrowed, not failed (`app.py`).
