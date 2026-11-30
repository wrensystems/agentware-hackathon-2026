---
title: November bank export and reconciliation issues
source_name: 06-bank-export.csv
observation: obs_3862c33f5779
mission: mis_f57e166d50b9
filed: 2026-11-30
context_used: [mem_r_pref_filing, mem_r_pref_uncertainty, mem_r_belief_llm_rerank, mem_r_pref_decisions]
cited_urls: []
flags: [broken-data, conflicting-values]
---

## Summary

`06-bank-export.csv` is a bank-style transaction export with no named bank or author. It lists ten purported transactions, mostly dated November 2026, and states a GBP total of £1,000.00. The total does not reconcile with the supplied rows, and several rows are malformed. This note records what the file says; it does not establish what cleared an account.

## Key details

- The file labels its columns `txn_id`, `date`, `description`, `amount_gbp`, and `category`. It contains ten transaction lines and one `TOTAL` line. It does not say whether the ten lines cover a full statement period or what the footer is meant to total.
- The four transaction lines without structural diagnostics are listed by the file as: row 2, 2 November, Larkfield Market groceries (−£64.20); row 8, 12 November, Quillfeather Labs salary (+£2,410.00); row 9, 14 November, cinema (−£21.50); and row 11, 18 November, gym (−£35.00).
- Row 12 states £1,000.00 in `amount_gbp`. That is the file's figure, not a verified net amount or balance.

## What this changes for you

- `mem_r_pref_filing`: This is a clear case for keeping the export's claims apart from the checks, as in [[filing-conventions]]. Keep the note as a record of what arrived, but don't use the export to update a ledger or budget as-is.
- `mem_r_pref_uncertainty`: The check covers all ten supplied transaction lines, not a sample of confirmed bank entries. The arithmetic is exact for the stated row selections, but the file gives no independent evidence of completeness or accuracy. That is the uncertainty that matters here.
- `mem_r_belief_llm_rerank`: Unchanged. The export contains no retrieval evaluation or evidence about LLM re-ranking in personal archives; see [[opinions-in-progress]].
- `mem_r_pref_decisions`: You decide whether to obtain a replacement export. Nothing was imported and no one was contacted.

## Checks

I checked the visible rows against the parser diagnostics and recomputed both diagnostic subtotals. Adding only rows 2, 8, 9 and 11 gives £2,289.30. Adding all ten recovered transaction rows, including malformed rows and both entries for the repeated ID, gives £1,011.54. Neither matches the file's £1,000.00 footer. These are arithmetic checks on the supplied text, not competing estimates of the correct total. No web check was made: there is no named issuer, public source or original statement against which to authenticate the entries or determine the intended total.

## Problems found

- **d1 — row 3 (`T-1002`), `description`:** The rent description opens a quote without closing it. The parser split the line on delimiters rather than consuming subsequent lines. The recovered fields are not validated.
- **d2 — row 4 (`T-1003`), all fields:** The phone-plan line uses semicolons instead of the header's comma delimiter.
- **d3 — row 5 (`T-1004`), `date`:** The refund line says `2026-13-07`; month 13 is impossible.
- **d4 — row 6 (`T-1005`), column count:** The council-tax line has a sixth field after `category`; the header specifies five.
- **d5 — row 7, `txn_id`:** `T-1005` repeats row 6's ID. Both lines show the same council-tax charge of −£142.00, but the file cannot establish whether this is one charge or two. Neither row was selected as authoritative.
- **d6 — row 10 (`T-1008`), `date`:** The water-bill line says `2026-11-31`; November has no 31st.
- **d7 — row 12, `amount_gbp`:** The export states £1,000.00; the habitat diagnostic gives £2,289.30 for the four rows without row-level diagnostics and £1,011.54 for all ten recovered transaction rows. The recalculation agrees with the diagnostic, but none of the three figures is established as the correct total.
- No quarantined segments.

## For you to decide

Task: **Decide whether to obtain a corrected bank export.** If you need these entries for reconciliation, use a fresh export or the original statement to resolve the affected rows and determine what the total represents before importing anything.
