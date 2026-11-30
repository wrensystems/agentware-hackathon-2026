---
title: Team offsite invitation with conflicting schedule
source_name: 03-offsite-invite.eml
observation: obs_6134edea3378
mission: mis_ac4627c75e11
filed: 2026-11-30
context_used: [mem_r_pref_filing, mem_r_pref_decisions]
cited_urls: []
flags: [broken-calendar, conflicting-values, ambiguous-deadline]
---

## Summary
Jonah Pereira-Hale’s email says the team offsite is booked at the Harbour Room and asks recipients to accept the attached invitation so he can confirm numbers with the venue. The attachment has invalid dates and conflicts with the schedule in the email body.

## Key details
- **Jonah’s email, dated Friday, 27 November 2026:** Tuesday 16 February, 10:00–16:00 London time, at the Harbour Room. The body does not state a year. Jonah asks recipients to accept so he can confirm numbers with the venue “by Friday.”
- **Attached calendar invitation (`offsite.ics`):** “Team offsite,” Harbour Room, with Jonah listed as organizer. It gives a start of `2027-02-30 10:00` and an end of `2027-02-30 08:00`, both in `America/Los_Angeles`. These are the stated values, not usable event times.

## What this changes for you
- **`mem_r_pref_decisions`:** The email adds an RSVP decision for you, not a calendar commitment. The attachment is definitively invalid; the actual schedule is not confirmed. The source supports asking for a corrected invitation before deciding whether to accept. No one was contacted and nothing was accepted.
- **`mem_r_pref_filing`:** The preference is unchanged. The conflict makes it important to separate Jonah’s claims from the calendar checks, as described in [[filing-conventions]].
- No research result is reported, and the email has no bearing on your retrieval project or reranking views.

## Checks
No web lookup was needed. Comparing the two parts of the source confirms that they disagree. February has no 30th, and the attachment’s end clock time is two hours earlier than its start on the same stated date. These checks establish that the attachment is unusable, not that the body is correct. The booking, intended schedule, and exact deadline for confirming numbers were not independently verified; the email is the only available evidence for this private event.

## Problems found
- **d1 — calendar event 1, `DTSTART`:** `20270230T100000` is invalid because 30 February 2027 does not exist.
- **d2 — calendar event 1, `DTEND`:** `20270230T080000` is invalid for the same reason.
- **d3 — calendar event 1, inverted range:** The attachment’s end clock time is 08:00 and its start is 10:00 on the same stated date in the same zone.
- **d4 — calendar event 1, schedule conflict:** Jonah’s body text says Tuesday 16 February, 10:00–16:00 London time, with no year stated; the attachment says 30 February 2027, start 10:00 and end 08:00, `America/Los_Angeles`. Neither is taken as authoritative.
- **Deadline ambiguity:** Jonah says “by Friday” without giving a date, and the email itself is dated on a Friday.
- No quarantined segments.

## For you to decide
Decision task: whether to ask Jonah for a corrected invitation and the exact headcount deadline before deciding whether to RSVP.
