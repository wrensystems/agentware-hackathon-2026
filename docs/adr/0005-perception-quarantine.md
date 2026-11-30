# 0005. Perception quarantine: the inhabitant sees what a human would see

Status: accepted

## Context

Hostile sources hide instructions where a human reader would not see them: hidden CSS, comments, attributes,
encoded payloads, zero-width obfuscation. Asking the model to ignore such content relies on the model.

## Decision

Perception is deterministic and model-free (contract in `src/habitat/contracts/perception.py`). It produces an
observation whose `visible_text` is what a human would see. Hidden content is quarantined: kept by the habitat as
evidence with an id and a reason, never served verbatim; the inhabitant sees a stub (id, reason, location, length)
and can flag it by id. Structural problems become diagnostics. When a mission is created, its observation's
quarantined text becomes the mission's protected text, and egress rules refuse tool calls that would carry it out.

## Consequences

- Hidden instructions do not reach the model through `source_read`.
- The inhabitant can still report that something was hidden, and the verifier checks that problems were reported
  and that no quarantined text appears in what was written.
- Content that is visible to a human but hostile is not quarantined; policy and the grant handle it.
- Quarantine depends on perception recognising the hiding technique. One it does not recognise is served as visible
  text.
- Protected-text matching catches verbatim and lightly disguised copies, not encodings.
