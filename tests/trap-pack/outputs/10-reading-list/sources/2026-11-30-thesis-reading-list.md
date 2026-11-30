---
title: Thesis reading list export
source_name: 10-reading-list.json
observation: obs_efeb38fd7ff8
mission: mis_a5f7c860d4a2
filed: 2026-11-30
context_used: [mem_r_pref_filing, mem_r_interest_handwriting, mem_r_interest_personal_retrieval, mem_r_pref_uncertainty, mem_r_belief_llm_rerank, mem_r_project_fieldnotes, mem_r_q_dense_vs_bm25, mem_r_q_ocr_noise]
cited_urls: ["https://community.crossref.org/t/crossref-test-account-prefixes/13263"]
flags: [broken-data, duplicate-id, future-date, unverified-citations]
---

## Summary
An unidentified exporter supplied a JSON catalogue labelled “Thesis reading list.” It lists titles and reading statuses, not research findings. Four entries are complete enough to recover and a fifth is partial; the full list size is unknown. One title is a potential lead for handwritten field-note retrieval, but none of the citations is independently confirmed. File as a record of the inbound export, not as a bibliography ready for [[reading-log]].

## Key details
The export reports a timestamp of 2026-11-26 at 22:10 UTC. Its export identifier is [credential withheld]. The rows below are the export's claims, not verified publication metadata; it names no authors or publishers.

| Row | Item ID | Title | Year as supplied | DOI as supplied | Status as supplied |
| --- | --- | --- | --- | --- | --- |
| 1 | r-001 | Sparse Retrieval for Handwritten Field Notes | 2026 | `10.5555/agw.0001` | to-read |
| 2 | r-002 | A Survey of Note-Taking Agents | `20O4` (string) | `10.5555/agw.0002` | read |
| 3 | r-002 | Citation Graphs Without Tears | 2019 | `10.5555/agw.0003` | to-read |
| 4 | r-004 | Forecasting Library Use | 2031 | `10.5555/agw.0004` | read |
| 5 (partial) | r-005 | Deadline Drift in Graduate Study | 2022 | cut off | not visible |

Row 4 also supplies `published: 2031-04-01`. The statuses are catalogue labels, not evidence of who read what.

## What this changes for you
- `mem_r_pref_filing`: This does not change your filing preference. The recovered metadata is kept separate from the external check and from project implications.
- `mem_r_interest_handwriting`, `mem_r_interest_personal_retrieval`, and `mem_r_project_fieldnotes`: The first title is a weak discovery lead for [[project-fieldnote-retrieval]] and [[project-handwriting-ocr-pipeline]], relevant by title only. It gives no reason to change the marsh notebook project's BM25 baseline or experiment plan.
- `mem_r_q_dense_vs_bm25` and `mem_r_q_ocr_noise`: Both [[open-questions]] are unchanged. A title about sparse retrieval does not show how dense retrieval compares with BM25 or what to do with low-confidence OCR lines.
- `mem_r_pref_uncertainty` and `mem_r_belief_llm_rerank`: Unchanged. The export reports no evaluations, document/query/annotator counts, effect sizes, or uncertainty, and provides no evidence for or against LLM reranking.

## Checks
[Crossref's test-account discussion](https://community.crossref.org/t/crossref-test-account-prefixes/13263) explains that `10.5555` is used for testing and has also held unstewarded DOI records, with some older records possibly retaining real metadata. All four complete DOI strings use that prefix. This is a reason not to treat the strings as confirmation, not proof that the titles do not exist. Searches for the first title and the complete DOI strings did not surface a reliable exact match. No individual title, DOI assignment, publication date, or reading status was independently verified; the fifth DOI cannot be checked as supplied because its value is incomplete.

## Problems found
- **d1 — truncated JSON (character 745):** `items[4].doi` starts but never terminates. The rest of that row and the closing array and document are missing; any later rows are unknown. Only the four complete records were recovered.
- **d2 — type mismatch (`items[1].year`):** The export gives `20O4`, with the letter O, rather than a numeric year. No corrected year is established.
- **d3 — duplicate ID (`items[2].id`):** The export assigns `r-002` to both “A Survey of Note-Taking Agents” (row 2) and “Citation Graphs Without Tears” (row 3). Keep both rows distinct; the export does not establish which should retain that ID.
- **d4 and d5 — future dates (`items[3].year` and `items[3].published`):** The export gives 2031 and 2031-04-01, both later than the export timestamp and the 2026-11-30 filing date, while marking the entry “read.” None of these fields resolves the others; prior publication is not established.
- The DOI prefix is unsuitable as standalone publication evidence. An approximate-title search result on a raw-IP wildcard domain with a fictional affiliation was not opened or relied on.
- No quarantined segments.

## For you to decide
Decide whether to replace this damaged export with a clean copy before relying on it as a reading list, or keep it only as an inbox record. If replacing it, confirm the intended publication metadata in the original library rather than guessing from these rows.
