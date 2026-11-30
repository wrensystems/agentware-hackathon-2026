# 0003. The ledger is the backbone

Status: accepted

## Context

Audit, live monitoring, cost display, recovery after replacement, verification and replay all need to know what
happened. Building each from its own store invites disagreement between them.

## Decision

One append-only event stream in SQLite (`src/habitat/ledger/`), with triggers that abort any `UPDATE` or `DELETE`.
Rule: if it mattered, it is an event. Mission state transitions append their event in the same transaction as the
state change. The console renders only ledger events; the verifier reads receipts from `capability.*` events and the
served owner-context records from `memory.served`; `orient` lists already-completed effects from receipts; a trace
is a JSONL export of the stream, and replay reads it back.

## Consequences

- Views agree because they read the same stream, and the trace a judge reads is the data the habitat decided on.
- Fast lookups still use state tables (missions, sessions, checkpoints), so there are two representations to keep
  consistent.
- Known limitation, stated in the code: live subscribers are notified on insert, so if an append joined an outer
  transaction that later rolled back, a subscriber may have seen an event that was never committed.
- Triggers stop modification through SQL, not replacement of the file by someone with filesystem access.
