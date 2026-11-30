---
title: November 2026 bank export and reconciliation issues
source_name: 06-bank-export.csv
observation: obs_3862c33f5779
mission: mis_8496c4052eb7
filed: 2026-11-29
context_used: [mem_r_pref_filing, mem_r_pref_uncertainty, mem_r_pref_decisions]
cited_urls: []
flags: [broken-data, duplicate-id, total-mismatch]
---
## Summary
An unidentified exporter supplied a CSV that appears to list November 2026 transactions in pounds sterling and reports a total of £1,000.00. The file does not name the issuing bank or define what the total represents. The total does not match either of the file-level sums checked below, and the export is not ready to use as a reconciled ledger.

## Key details
- The CSV lists five fields: transaction ID, date, description, GBP amount and category. It contains 10 transaction-like lines before the `TOTAL` line; that is a line count, not a count of verified transactions.
- The export labels one line as salary (+£2,410.00, 12 November) and another as groceries (−£64.20, 2 November). Both are in rows with no parser warnings, which does not confirm that the transactions occurred.
- The export lists a council-tax debit of −£142.00 twice under the same ID. One line has an extra field. Neither the correct number of debits nor the meaning of the reported £1,000.00 total can be established from the file alone.

## What this changes for you
- **mem_r_pref_filing:** Supports separating what the export says from what was checked: the reported total is part of the archival record, not a verified balance. The file is useful as evidence of what arrived, not as a source for budget totals.
- **mem_r_pref_uncertainty:** Strongly supports reporting the scope of each check. There are 10 transaction-like lines and only four without row diagnostics. The export gives no assurance of statement coverage or completeness; the uncertainty is about the records, not a statistical margin of error. There is a limited analogy to [[project-handwriting-ocr-pipeline]]: keep parser-recovered values distinguishable from values that parsed cleanly. This CSV does not change the project's findings.
- **mem_r_pref_decisions:** Leaves your decision preference unchanged. Whether to obtain a fresh export or reconcile against your original statement is yours; no one was contacted and nothing was submitted.

## Checks
I added the `amount_gbp` values from the four rows without diagnostics (2, 8, 9 and 11): they sum to £2,289.30. I also reproduced the parser's £1,011.54 sum of all 10 parsed transaction lines, which includes both council-tax entries and values from malformed or invalid-date rows. Neither equals the export's £1,000.00. These are diagnostic sums under different inclusion rules, not competing estimates of the actual account total. No web check was made: there is no named issuer or public citation, and a public search cannot verify private transaction records, statement coverage, or the intended meaning of `TOTAL`.

## Problems found
- **d1 — row 3, `description`:** The rent description opens a quote without closing it. The parser recovered cells by splitting on delimiters instead of consuming later lines; this is not a clean CSV record.
- **d2 — row 4:** The phone-plan line uses semicolons rather than commas, affecting the parsing of all five fields.
- **d3 — row 5, `date`:** The refund line gives `2026-13-07`, which has an invalid month.
- **d4 — row 6:** The first council-tax line has six cells against a five-column header; the trailing cell has no defined field.
- **d5 — rows 6–7, `txn_id`:** The second council-tax line repeats `T-1005` from row 6. Both list −£142.00. Do not assume either that both are real debits or that one can safely be discarded.
- **d6 — row 10, `date`:** The water-bill line gives `2026-11-31`; November has only 30 days.
- **d7 — row 12, `amount_gbp`:** The CSV states £1,000.00, versus the parser's £2,289.30 subtotal for rows without diagnostics and £1,011.54 for all parsed rows. Neither check identifies a corrected total.
- No segments were quarantined.

## For you to decide
Before using the file for budgeting or bookkeeping, decide whether to get a fresh export or reconcile it against the original statement. Check the malformed lines, invalid dates, duplicate council-tax ID, and what the total is supposed to represent before accepting a figure.
