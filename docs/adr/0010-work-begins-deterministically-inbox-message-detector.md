# 0010. Work begins deterministically: inbox, message or detector

Status: accepted

## Context

At the milestone a mission began only when a file landed in the inbox. A habitat that lives with a person must also
answer them and sometimes speak first. A model that periodically decides whether anything is worth doing would let
a model create work, and so spend and act, on its own initiative.

## Decision

A `Responsibility` may use any of three triggers, all deterministic code (`src/habitat/contracts/missions.py`):

- `accepts(observation)`: a source arrived (`Habitat.perceive`).
- `on_message`: the owner said something (`Habitat.owner_says`), one mission per message.
- `detect(ctx)`: a pure function over the clock, memory, organ state and the ledger returns `TriggerHit`s
  (`Habitat.detect`). Each hit has a `dedupe_key`; a key that has fired once never creates a second mission
  (table `habitat_triggers`), and `trigger.fired` is recorded.

The supervisor runs detectors every 20 seconds unless `HABITAT_PROACTIVE=0`.

## Consequences

- No model decides that work exists; a model only does work the habitat already created.
- Proactivity is as good as the detectors, which today are a daily morning-briefing window and one check-in per
  signal from the life organ. They notice nothing they were not written to notice.
- A detector that misfires creates real missions that cost money; the dedupe key bounds repetition, not volume.
