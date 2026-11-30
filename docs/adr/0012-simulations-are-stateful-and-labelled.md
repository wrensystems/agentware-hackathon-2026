# 0012. Simulations are stateful and labelled

Status: accepted

## Context

Showing a habitat that acts in a person's physical world needs something to act on, and this repository should
not control real devices. A stub returning "done" would show nothing about governance; a demo that looks like
hardware control would be dishonest.

## Decision

Where a territory is simulated, the simulation has real, persistent, inspectable state, and it is labelled at every
level. The home organ (`src/habitat/organs/home/`) keeps devices and readings in SQLite; room temperature drifts
lazily from the injected clock. The organ and its capabilities set `simulated = True`; every `home_set` result,
receipt and `world.changed` event carries `simulated: true`; failures are prefixed `[simulation]`; `orient` marks
simulated tools; the interface shows a "SIMULATED HOME" banner. The full policy applies: device grants, thermostat
range, quiet hours, a change count per mission, and a front-door lock no inhabitant or approval can change.

The calendar and task list are not simulations: they are habitat-native stores, connected to no external service.

## Consequences

- It proves the governance path, not hardware safety: real devices fail, lag and are changed by others.
- Inhabitants are told what is simulated; in trace 07 the model said so in its reply.
- Replacing the simulation with a real integration is a new organ, with its own risks.
