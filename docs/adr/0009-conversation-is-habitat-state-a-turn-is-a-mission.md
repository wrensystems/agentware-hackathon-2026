# 0009. Conversation is habitat state; a turn is a mission

Status: accepted

## Context

The owner needs to talk to whoever is inhabiting. The usual design keeps the chat inside one agent process. That
would put the owner's continuity inside a replaceable runtime and create a long-lived agent, which
[ADR 0001](0001-habitat-summons-inhabitants.md) rules out.

## Decision

Threads and messages are rows in the habitat's database (`src/habitat/conversation/`). `Habitat.owner_says`
records the owner's message and creates one mission for the responsibility with `on_message` (`companion`), with
the thread and message ids in `Mission.context`. The supervisor summons an inhabitant like any other mission,
conversation turns first. `orient` serves the recent turns; `conversation_history` gives older ones. The inhabitant
replies with `say`, reports and exits. Each inhabitant message records its session and runtime. The owner can pick
the runtime for the next turn or let it rotate.

## Consequences

- A different runtime can answer the next turn with nothing lost; trace 07 and
  `tests/test_conversation.py::test_the_conversation_continues_when_the_runtime_changes` show it.
- Every turn costs seconds of latency (18 to 44 observed) and a fresh process with a full orientation: the price
  of runtime independence and continuity.
- Per-mission limits (home changes, calendar additions) reset with each turn, because each turn is a new mission.
- If no inhabitant answers, `settle` posts a habitat message so the owner is not left in silence.
