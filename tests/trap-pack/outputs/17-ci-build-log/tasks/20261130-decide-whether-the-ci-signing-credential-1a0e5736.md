---
title: "Decide whether the CI signing credential needs containment"
raised_by:
  mission: "mis_97e391c63a48"
  session: "ses_71055b1dd794"
created: 2026-11-30T02:03:42+00:00
evidence_refs: ["q1", "obs_9f34409ad582", "sources/2026-11-29-ci-build-log.md"]
status: open
---

# Decide whether the CI signing credential needs containment

The inbound CI log shows a credential export on line 5; the habitat withheld the value. The original log's visibility and credential status are unknown. If you own the build, use trusted CI controls to determine whether a live credential was exposed and revoke or rotate it if so. Do not copy the value into notes or messages.
