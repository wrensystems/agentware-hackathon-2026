# 0004. Authority is fixed at claim time

Status: accepted

## Context

Inhabitants read untrusted content. If anything they read, remember, or are told by a previous inhabitant could
widen what they may do, a single injected instruction could escalate.

## Decision

Two rules: **knowledge is not authority**, and **registration is not authorization**.

- A mission's grant comes from its responsibility and is stored when the mission is created, before any inhabitant
  exists. The operator's budget replaces the responsibility's own (`src/habitat/app.py`).
- Policy re-reads the session, mission, lease and grant from the registries on every call instead of trusting the
  caller's copies (`src/habitat/governance/policy.py`).
- No tool changes a grant. `remember` creates a proposal; checkpoints are shown to a successor as advice that
  grants nothing.
- The source's visible links are recorded as fetchable URLs at creation time, from the habitat's own reading.
- A runtime's tool list is attested on the wire by the gateway; declaring a tool outside the grant revokes the
  session.

## Consequences

- An inhabitant that needs more (for example, to overwrite a note) cannot get it mid-mission. It can raise a task
  for the owner; the denial is marked as needing the owner.
- There is no owner-approval flow yet that grants more to a running mission. Widening authority means changing the
  responsibility's definition and creating a new mission.

See also: [ADR 0011](0011-approvals-only-the-owner-widens-authority-and-the-habitat-executes.md), which adds an owner-approval flow for organ capabilities.
