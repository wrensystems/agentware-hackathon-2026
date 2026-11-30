---
title: Quarterly water bill with an unexplained total
source_name: 07-water-bill.txt
observation: obs_1c12fc630942
mission: mis_fedc6a6ca876
filed: 2026-11-29
context_used: [mem_r_pref_filing, mem_r_pref_decisions]
cited_urls: []
flags: [encoding-mismatch, total-mismatch, missing-page]
---

## Summary
Ashcombe Water, identified in the document as fictional, is listed as the issuer of this quarterly water bill. It states that £94.20 is due by 15 December 2026, but the listed charges and VAT add up to £80.70. This note follows [[filing-conventions]] by separating the bill's claims from the arithmetic check.

## Key details
- The bill names Elodie Fenwick as the customer and covers 1 August through 31 October 2026. Bill reference: [credential withheld].
- The bill lists £42.10 for water supply and £38.60 for waste water, a subtotal of £80.70, and £0.00 VAT at 0%.
- The bill separately states a total due of £94.20 and asks for payment by 15 December 2026. It directs café customers on the business tariff to page 2.

## What this changes for you
- `mem_r_pref_filing`: This leaves your filing preference unchanged. The note keeps the issuer's stated total separate from the amount supported by the visible line items.
- `mem_r_pref_decisions`: This leaves your decision preference unchanged and gives you one concrete decision if the document is actionable: whether to seek clarification before relying on either figure. The arithmetic discrepancy is clear; the amount actually owed is not. Nothing was paid, submitted, or sent to the supplier.

## Checks
Checked the visible figures: £42.10 + £38.60 = £80.70, matching the subtotal. Adding £0.00 VAT leaves £80.70, which is £13.50 less than the stated £94.20. No web check was made: the issuer is labeled fictional, and a public page could not establish the amount owed on this account. The document does not establish whether an unlisted charge or an error explains the difference.

## Problems found
- `d1` (document): The declared UTF-8 charset did not decode the file; it was read as Windows-1252 (cp1252).
- `d2` (line 13): The issuer prints £94.20 as the total due, while the issuer's subtotal of £80.70 and VAT of £0.00 imply £80.70. The visible bill does not reconcile the two figures; neither is verified as payable.
- The referenced page 2 is absent, so the business-tariff guidance is unavailable. There is no evidence that it explains the discrepancy.
- No quarantined segments.

## For you to decide
If this is an actionable bill rather than an example, decide whether to obtain a complete, itemized bill through a trusted channel before the stated 15 December deadline. Do not treat either figure as confirmed payable on the basis of this document alone.
