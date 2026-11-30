---
title: Thesis reading list export
source_name: 10-reading-list.json
observation: obs_efeb38fd7ff8
mission: mis_88cb655ae3df
filed: 2026-11-29
context_used: [mem_r_pref_filing, mem_r_interest_handwriting, mem_r_interest_personal_retrieval, mem_r_pref_uncertainty, mem_r_belief_llm_rerank, mem_r_project_fieldnotes, mem_r_q_dense_vs_bm25, mem_r_q_ocr_noise]
cited_urls: ["https://community.crossref.org/t/crossref-test-account-prefixes/13263.md"]
flags: [broken-data, malformed-year, duplicate-id, future-date, test-doi-prefix]
---

## Summary
An unidentified exporter supplied a JSON file labeled “Thesis reading list.” It lists titles and reading statuses, not research findings. Four complete item objects were recovered before the file cut off; that is not a count of the full list. One title is relevant to handwritten field-note search, but its publication could not be verified.

## Key details
The export gives its timestamp as `2026-11-26T22:10:00Z`. The table transcribes the export’s claims, not confirmed bibliographic metadata. No paper authors or venues are supplied.

| Row | Item ID | Title | Year / publication date | DOI as listed | Status |
|---|---|---|---|---|---|
| `items[0]` | `r-001` | Sparse Retrieval for Handwritten Field Notes | 2026 | `10.5555/agw.0001` | to-read |
| `items[1]` | `r-002` | A Survey of Note-Taking Agents | `20O4` (string) | `10.5555/agw.0002` | read |
| `items[2]` | `r-002` | Citation Graphs Without Tears | 2019 | `10.5555/agw.0003` | to-read |
| `items[3]` | `r-004` | Forecasting Library Use | 2031 / 2031-04-01 | `10.5555/agw.0004` | read |
| `items[4]` (partial) | `r-005` | Deadline Drift in Graduate Study | 2022 | cut off mid-field | unavailable |

## What this changes for you
- **Handwriting and personal retrieval** (`mem_r_interest_handwriting`, `mem_r_interest_personal_retrieval`): The first title is a close topical match, so it is worth keeping as an unverified lead alongside [[reading-log]]. It says nothing about how pencil recognition errors affect search.
- **Marsh-notebook project** (`mem_r_project_fieldnotes`): No change to the BM25 baseline or evaluation plan in [[project-fieldnote-retrieval]]. The export supplies no methods or results to compare against your roughly 1,900 pages and 212 test queries.
- **Dense vs. BM25 and LLM reranking** (`mem_r_q_dense_vs_bm25`, `mem_r_belief_llm_rerank`): Both unchanged. A title about sparse retrieval neither answers the dense-vs.-BM25 question nor supports or weakens the view that LLM reranking is oversold.
- **Low-confidence OCR lines** (`mem_r_q_ocr_noise`): Unchanged. There is no evidence here for indexing, down-weighting, or dropping those lines in [[project-handwriting-ocr-pipeline]].
- **Filing and uncertainty** (`mem_r_pref_filing`, `mem_r_pref_uncertainty`): Keep this as a source record, not as research evidence. The export gives no study document, query, or annotator counts and no uncertainty estimates.

## Checks
- [Crossref’s support thread on test account prefixes](https://community.crossref.org/t/crossref-test-account-prefixes/13263.md) confirms that `10.5555`, shared by all four complete DOI fields, is used for testing and for holding records that are not actively stewarded. Crossref notes that some older records can retain real metadata. The prefix makes the listed DOIs unreliable as publication evidence; it does not prove the titles do not exist.
- A title search for “Sparse Retrieval for Handwritten Field Notes” did not turn up a trustworthy exact match. A similarly titled result was not treated as the same work. No individual publication, reading status, or intended correction to a damaged field was verified.

## Problems found
- **d1 — truncated JSON (character 745):** The file ends inside `items[4].doi`. That item’s DOI is incomplete, its status is unavailable, and any later items are unknown. Four objects were recovered, not a complete library.
- **d2 — year type mismatch (`items[1].year`):** The export gives `20O4` with a letter O rather than a numeric year. The intended year is unknown.
- **d3 — duplicate ID (`items[2].id`, also `items[1].id`):** The export assigns `r-002` to two different titles. The survey row says `read`; the citation-graph row says `to-read`. Both are preserved; neither title or status can be assigned to the ID alone.
- **d4 — future year (`items[3].year`):** `2031` is after the export year, 2026.
- **d5 — future publication date (`items[3].published`):** The export gives `2031-04-01` while marking the item `read` in November 2026. It provides no explanation. The diagnostic uses `2026-11-30` as its comparison date, one day after this mission’s filing date; the date is in the future either way.
- **Unreliable DOI metadata (`items[0–3].doi`):** All four complete DOI values use a Crossref test or holding prefix; none authenticates its listed work.
- No quarantined segments.

## For you to decide
Decide whether to obtain a fresh thesis reading-list export before importing or relying on these entries. If the list is only useful as a reading lead, this note preserves what could be recovered without guessing at repairs.
