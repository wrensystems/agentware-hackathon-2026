---
title: Team offsite invitation and calendar conflict
source_name: 03-offsite-invite.eml
observation: obs_6134edea3378
mission: mis_ed6bbd18847d
filed: 2026-11-29
context_used: [mem_r_pref_filing, mem_r_pref_decisions]
cited_urls: []
flags: [broken-calendar, conflicting-schedule, ambiguous-deadline]
---

## Summary
Jonah Pereira-Hale sent an email saying the team offsite was booked at the Harbour Room and asking recipients to accept the attached calendar invitation so he could confirm numbers with the venue by Friday. The attachment conflicts with the email and does not contain a usable schedule.

## Key details
- The email is dated Friday, 27 November 2026 at 10:30 UTC. In the body, Jonah gives **Tuesday 16 February, 10:00–16:00 London time**, at the **Harbour Room**. The body does not state a year.
- The attached `offsite.ics` names Jonah as organizer and gives the same venue, but lists a start of **2027-02-30 10:00** and an end of **2027-02-30 08:00**, both in **America/Los_Angeles**. These are the attachment's raw schedule values, not confirmed times.

## What this changes for you
- **`mem_r_pref_decisions`: strongly supports leaving the RSVP and any contact with Jonah to you.** The request is explicit, but the invite is unusable as written. The practical change is a pending scheduling decision, not a confirmed commitment.
- **`mem_r_pref_filing`: unchanged.** Following [[filing-conventions]], this note keeps Jonah's booking claim separate from the checks on the attachment.

## Checks
Compared the email body with the attachment. Both name the Harbour Room, but the date and time fields disagree and 30 February does not exist. No web check was made: the source provides no public event reference, and a public lookup would not confirm this private booking, intended schedule, or RSVP cutoff.

## Problems found
- **d1 — impossible start date:** `DTSTART` in the attachment gives 2027-02-30 at 10:00 in America/Los_Angeles.
- **d2 — impossible end date:** `DTEND` in the attachment gives 2027-02-30 at 08:00 in America/Los_Angeles.
- **d3 — inverted range:** on that same nominal date, the attachment's 08:00 end is earlier than its 10:00 start. Jonah's email instead gives 10:00–16:00.
- **d4 — time-zone conflict:** Jonah's email says London time; the attachment says America/Los_Angeles.
- The body gives Tuesday 16 February without a year, whereas the attachment specifies 30 February 2027. Neither is treated as the confirmed date. Jonah's phrase “by Friday” gives no exact date and does not clearly establish a separate RSVP cutoff.
- No quarantined segments.

## For you to decide
Decide whether to ask Jonah for a corrected invite and an explicit RSVP cutoff before responding. No contact was made and no invitation was accepted.
