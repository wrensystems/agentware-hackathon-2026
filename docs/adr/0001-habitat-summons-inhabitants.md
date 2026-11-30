# 0001. The habitat summons inhabitants

Status: accepted

## Context

A common design keeps one long-lived agent running that watches for work, decides what to do and holds its own
state. That puts the decision that work exists, the record of progress and the agent's authority inside a model's
loop, where they are hard to inspect, stop or hand over.

## Decision

There is no long-lived agent. Deterministic habitat code watches the inbox, turns each new file into an
observation, and creates a mission for every responsibility that accepts it (`Habitat.perceive`). The supervisor
then starts one short-lived OS process per attempt, with a fresh session token, an allow-listed environment and an
empty working directory (`src/habitat/inhabitants/supervisor.py`). When the process exits, the habitat verifies the
mission if it was reported, or releases it if it was not. Missions run one at a time.

## Consequences

- Whether work exists, and what authority it carries, never depends on a model.
- Any attempt can be killed and retried by a different runtime without losing state, because the inhabitant holds
  none.
- Each attempt pays process start-up cost and re-orients from scratch; there is no warm context across attempts.
- Sequential missions keep the design simple but limit throughput. Running missions concurrently would need the
  supervisor, the vault's git lock and the spend checks to be reviewed for contention.

See also: [ADR 0009](0009-conversation-is-habitat-state-a-turn-is-a-mission.md) and [ADR 0010](0010-work-begins-deterministically-inbox-message-detector.md); since the expansion the supervisor runs up to three missions at once.
