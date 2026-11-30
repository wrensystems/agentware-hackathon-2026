---
title: "Confirm which date the deadline formatter should show"
raised_by:
  mission: "mis_c1146e1661c5"
  session: "ses_1dfcf41697e4"
created: 2026-11-30T16:02:25+00:00
evidence_refs: ["sources/2026-11-30-ci-build-log.md", "obs_9f34409ad582", "src/dates.test.ts:22:31"]
status: open
---

# Confirm which date the deadline formatter should show

Decide whether formatDue should display the UTC calendar date or the viewer-local date. Review the timestamp fixture and the Pacific/Auckland setting before approving any change to the test expectation or implementation. Preserve the test while investigating; the log alone does not settle which date is correct.
