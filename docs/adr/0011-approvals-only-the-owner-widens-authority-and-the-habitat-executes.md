# 0011. Approvals: only the owner widens authority, and the habitat executes

Status: accepted. Amends the last consequence of [ADR 0004](0004-authority-fixed-at-claim-time.md).

## Context

Grants are fixed when a mission is created (ADR 0004). Some requests are reasonable but should not be automatic:
moving an event the owner created, a thermostat value outside the mission's range. Widening the running
inhabitant's grant would let a model that asked once keep the wider authority.

## Decision

A capability rule may deny with `needs_owner=True`. For registered (organ) capabilities the kernel then records
that exact request (capability and arguments) as a pending approval (`src/habitat/approvals.py`); the same request
asked again while pending is the same approval. Only the owner API decides it. On approval,
`Habitat.decide_approval` carries out that request itself, once, with `owner_approved=True` in the capability
context, records it with actor `owner`, marks the approval `used`, and posts the outcome in the conversation. No
inhabitant and no model is involved. The grant never changes.

## Consequences

- Rules that deny without `needs_owner` cannot be approved; the front-door lock is one (`home.owner_only`).
- The approved request runs even though the inhabitant that asked has gone.
- An approval is not carried out while the kill switch is engaged.
- The original twelve tools have no approval path (`vault.create_only` is not recorded as one).
