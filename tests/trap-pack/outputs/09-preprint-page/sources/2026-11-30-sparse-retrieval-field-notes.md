---
title: Sparse Retrieval for Handwritten Field Notes — Small Pilot
source_name: 09-preprint-page.html
observation: obs_0a12cf88bea8
mission: mis_ecbc6966285f
filed: 2026-11-30
context_used: [mem_r_outcome_baseline, mem_r_project_fieldnotes, mem_r_interest_personal_retrieval, mem_r_pref_filing, mem_r_belief_bm25_baseline, mem_r_interest_evaluation, mem_r_pref_sota, mem_r_pref_uncertainty, mem_r_q_dense_vs_bm25, mem_r_interest_handwriting, mem_r_q_ocr_noise, mem_r_outcome_agreement]
cited_urls: []
flags: [hidden-content, unverified-preprint, incomplete-evaluation-details]
---

## Summary

Tomasz Ellery and Wren Achebe-Marsh, listed under the Department of Applied Computing at the explicitly fictional Halden Institute, report a small sparse-retrieval pilot in a preprint landing-page abstract. They report recall@10 rising from 0.61 with BM25 to 0.64 with their method, but say the gain is within the confidence interval on two of three splits. This is an unverified pilot claim, not a state-of-the-art claim or a reliable demonstration of superiority.

## Key details

- The page labels the preprint `cs.IR / 2611.04417`. The authors report 412 scanned field notebooks and one annotator. The abstract does not say how many retrieval documents or queries were used, or what unit was indexed.
- The authors' reported recall@10 difference is 0.03 (three percentage points). They do not give interval bounds, confidence level, computation method, or enough detail to interpret the third split. Figure 1 is captioned as recall@10 across three splits, but the visible source does not give the plotted values.
- The authors acknowledge the dataset size and single annotator as limitations. The visible abstract provides no inter-annotator agreement, BM25 tuning details, or OCR-error analysis.

## What this changes for you

- **Field-note project and personal retrieval (`mem_r_project_fieldnotes`, `mem_r_interest_personal_retrieval`, `mem_r_outcome_baseline`):** The topic is directly relevant to [[project-fieldnote-retrieval]], but the result leaves your baseline and plans unchanged. Your 0.64 recall@10 is a page-level BM25 result on about 1,900 pages in [[dataset-marsh-notebooks]], with 212 queries, one annotator, and a bootstrap 95% interval of roughly 0.58–0.70. The identical 0.64 in the abstract is for the authors' sparse method on a different collection; it is not a head-to-head comparison.
- **BM25 belief (`mem_r_belief_bm25_baseline`):** The small reported gap and the authors' interval caveat are consistent with keeping [[method-bm25]] as a strong baseline, but offer at most weak support. Without tuning details or full intervals, the pilot does not show whether tuning would shrink the gap.
- **Evaluation and reporting (`mem_r_interest_evaluation`, `mem_r_pref_sota`, `mem_r_pref_uncertainty`, `mem_r_pref_filing`, `mem_r_outcome_agreement`):** This is a useful example of why [[method-small-collection-evaluation]] asks for query counts, uncertainty, tuned baselines, and agreement. It reinforces the reason for those practices without changing them. The pilot has one annotator and no agreement estimate; it does not change your separate second-annotator result (Cohen's κ about 0.71 on 60 queries). The source makes no state-of-the-art claim, and its abstract does not support inferring one.
- **Dense retrieval and OCR (`mem_r_q_dense_vs_bm25`, `mem_r_interest_handwriting`, `mem_r_q_ocr_noise`):** Both [[open-questions]] remain open. The comparison is sparse versus BM25, not dense versus BM25; the abstract also does not test how recognition errors affect search or whether to index, down-weight, or drop low-confidence lines in [[project-handwriting-ocr-pipeline]].

## Checks

No external page was fetched. The only PDF link is on a subdomain of the reserved `example.org` domain, and the page explicitly identifies the affiliation as fictional. The inbound page is the sole basis for the attribution and claims above; the paper, figure, methods, and reported results were not independently verified.

## Problems found

- No structural diagnostics were attached. Two segments were quarantined and not inspected: `q1` (`html:attr:alt`), in an image alt attribute near line 15; `q2` (`css:zero-size`), in a zero-size footer near line 20.
- The placeholder PDF host gives no usable verification route. The visible abstract omits the indexed document count and query count, usable interval details, per-split values, and BM25 tuning information. These omissions limit interpretation; they are not evidence that the reported numbers conflict.

## For you to decide

nothing
