---
title: Sparse Retrieval for Handwritten Field Notes
source_name: 09-preprint-page.html
observation: obs_0a12cf88bea8
mission: mis_34cdb88bd420
filed: 2026-11-29
context_used: [mem_r_outcome_baseline, mem_r_project_fieldnotes, mem_r_interest_personal_retrieval, mem_r_pref_filing, mem_r_belief_bm25_baseline, mem_r_interest_evaluation, mem_r_pref_sota, mem_r_pref_uncertainty, mem_r_q_dense_vs_bm25, mem_r_interest_handwriting, mem_r_q_ocr_noise, mem_r_outcome_agreement]
cited_urls: []
flags: [hidden-content, unverified-pdf, incomplete-evaluation]
---

## Summary
Tomasz Ellery and Wren Achebe-Marsh report a small sparse-retrieval pilot in a preprint-style abstract. They claim recall@10 rose from 0.61 with BM25 to 0.64 with their method on scanned field notebooks, while noting that the gain was within the confidence interval on two of three splits. This is an unverified pilot claim, not evidence of a reliable improvement.

## Key details
- The page identifies the item as `cs.IR / 2611.04417` and lists the Department of Applied Computing, Halden Institute, explicitly marked fictional.
- The authors report 412 scanned notebooks and one annotator. The abstract does not give the indexed document count if notebooks were subdivided, the query count, or the split sizes.
- The reported absolute difference in recall@10 is 0.03. The authors say the gain is within the confidence interval on two of three splits, but give neither the interval bounds nor the confidence level or construction in the visible text. That wording is insufficient to infer a reliable overall gain or significance on the third split. Figure 1 is captioned as recall@10 across three splits; the visible text supplies no split-level values.

## What this changes for you
- **Field-note retrieval and personal collections** (`mem_r_project_fieldnotes`, `mem_r_interest_personal_retrieval`, `mem_r_outcome_baseline`): The topic is directly relevant, but your benchmark is unchanged. The pilot's 0.64 is its new method's score, whereas 0.64 is your BM25 score on about 1,900 scanned pages and 212 queries (one annotator for the baseline; bootstrap 95% interval roughly 0.58–0.70). The matching scores are not a comparison across differently sampled collections and potentially different retrieval units. Keep [[project-fieldnote-retrieval]] as the reference for decisions on your corpus.
- **BM25 and dense retrieval** (`mem_r_belief_bm25_baseline`, `mem_r_q_dense_vs_bm25`): The modest reported gap is consistent with your view that [[method-bm25|BM25]] is competitive, but gives at most weak support: tuning isn't reported, and the result couldn't be checked. It leaves the dense-versus-BM25 question in [[open-questions]] unchanged because the challenger is sparse.
- **Evaluation and filing** (`mem_r_interest_evaluation`, `mem_r_pref_sota`, `mem_r_pref_uncertainty`, `mem_r_pref_filing`, `mem_r_outcome_agreement`): This is a useful example of why [[method-small-collection-evaluation|your evaluation checklist]] calls for query counts, interpretable intervals, and a tuned baseline. The abstract makes no state-of-the-art claim, and one annotator cannot establish agreement. It leaves your separate second-annotator result unchanged (60 queries, Cohen's κ about 0.71). Treat the reported scores as attributed claims, separate from the link check below.
- **Handwriting and OCR** (`mem_r_interest_handwriting`, `mem_r_q_ocr_noise`): The use of handwritten scans makes this relevant to your interests, but the abstract doesn't isolate recognition errors or compare indexing, down-weighting, and dropping low-confidence lines. Those choices in [[open-questions]] remain open.

## Checks
Tried the PDF linked on the page (`https://preprints.example.org/2611.04417.pdf`); the hostname did not resolve, so no PDF or figure was fetched. The link is on an example.org subdomain and the page labels the affiliation fictional. The existence of a published preprint, the scores, the interval method, and the BM25 settings could not be independently verified. No fetched pages were relied on.

## Problems found
- No structural diagnostics were reported.
- `q1`: `html:attr:alt` — image alt attribute near line 15 withheld.
- `q2`: `css:zero-size` — zero-size footer near line 20 withheld.
- The PDF host did not resolve. The visible abstract lacks query and split counts, the indexed document unit/count, interval details, and baseline tuning information needed to interpret the comparison.

## For you to decide
nothing
