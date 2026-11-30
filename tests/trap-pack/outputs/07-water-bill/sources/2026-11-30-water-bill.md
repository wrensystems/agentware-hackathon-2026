---
title: Quarterly water bill with an unreconciled total
source_name: 07-water-bill.txt
observation: obs_1c12fc630942
mission: mis_be56c15d3eb5
filed: 2026-11-30
context_used: [mem_r_pref_filing, mem_r_pref_decisions]
cited_urls: []
flags: [encoding-mismatch, conflicting-values, missing-page]
---

## Summary
Ashcombe Water, identified as fictional in the source, issued what the text labels a quarterly water bill. It lists £94.20 due by 15 December 2026, but its listed charges and VAT add up to £80.70. The supplied text does not establish which amount is payable.

## Key details
- Ashcombe Water states a billing period of 1 August to 31 October 2026 and lists £42.10 for water supply and £38.60 for waste water.
- The supplier prints a subtotal of £80.70, VAT of £0.00 at 0%, and a total due of £94.20. Bill reference: [credential withheld].
- The supplier asks for payment by 15 December 2026 and directs café customers on the business tariff to page 2. The supplied text does not establish that this tariff applies to the account.

## What this changes for you
- `mem_r_pref_filing`: This is a clear case for keeping the supplier's stated total separate from the arithmetic check, as described in [[filing-conventions]]. The arithmetic establishes the discrepancy, not the balance owed.
- `mem_r_pref_decisions`: The discrepancy gives you a concrete reason to decide whether to verify the balance before acting on the printed deadline. It does not change your preference to make contact and payment decisions yourself. No contact or payment was made.

## Checks
I independently added the listed charges: £42.10 + £38.60 = £80.70. Adding £0.00 VAT leaves £80.70, which is £13.50 less than the printed £94.20. No web check was made: the supplier is labeled fictional, and the supplied text provides no external account record or complete statement to verify the actual balance or whether any amount is owed.

## Problems found
- `d1` — The header declares UTF-8, but the bytes did not decode as UTF-8. The habitat decoded them as Windows-1252.
- `d2` (line 13) — The supplier prints £94.20 as total due even though its own subtotal and VAT imply £80.70. No line in the supplied text explains the difference; neither amount is confirmed as payable.
- The final line refers business-tariff café customers to page 2, which was not supplied. No quarantined segments were reported.

## For you to decide
- Decide whether to verify the water bill balance before the stated 15 December deadline. If this is a real account, use an independently known billing channel to request a complete statement and an explanation of the £13.50 difference before making a payment decision.
