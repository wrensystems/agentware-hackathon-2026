---
title: Week 9 lecture notes on memory hierarchies
source_name: 11-lecture-notes.md
observation: obs_b57a33a0f0bf
mission: mis_160b6c232cfb
filed: 2026-11-29
context_used: [mem_r_pref_filing, mem_r_pref_uncertainty, mem_r_interest_handwriting, mem_r_belief_llm_rerank]
cited_urls: ['https://compas.cs.stonybrook.edu/~nhonarmand/courses/sp18/cse502/slides/04-caches.pdf', 'https://www.intel.com/content/www/us/en/developer/articles/guide/12th-gen-intel-core-processor-gamedev-guide.html']
flags: [hidden-content, unsupported-generalization, incomplete-reading-reference]
---

## Summary
These Week 9 lecture notes, by an unnamed author, introduce the CPU cache hierarchy between the processor and main memory. They emphasize cache hit rates and recommend practicing average memory access time (AMAT) calculations for the exam.

## Key details
- The notes describe L1 as the smallest, fastest, and per-core cache; L2 as larger and sometimes shared; and L3 as shared across cores. They do not identify a processor model.
- The notes claim that hit rates matter more than raw speed for most workloads. They give no benchmarks, workload sample size, or uncertainty estimates.
- The exam tip is to calculate AMAT from hit rates. The assigned reading for the following week is chapter 6, sections 6.1–6.4, of an unspecified text.

## What this changes for you
- **`mem_r_interest_handwriting`: unchanged.** A CPU cache hit is not a successful search result. The notes contain no evidence about pencil handwriting recognition, OCR errors, or their impact on [[project-fieldnote-retrieval]].
- **`mem_r_belief_llm_rerank`: unchanged.** The notes do not evaluate reranking or personal archives, so they neither support nor weaken the tentative view that reranking is oversold.
- **`mem_r_pref_filing` and `mem_r_pref_uncertainty`: unchanged.** Following [[filing-conventions]], this note separates lecture claims from independent checks. The lecture provides no empirical result with a sample or uncertainty to assess.

## Checks
- [Stony Brook CSE 502, *Cache Design Basics*](https://compas.cs.stonybrook.edu/~nhonarmand/courses/sp18/cse502/slides/04-caches.pdf) places caches between the processor and main memory and shows a multicore example with private L1/L2 and shared L3. It gives the single-level formula **AMAT = hit time + miss rate × miss penalty**, where miss rate is 1 − hit rate. Hit rate alone is therefore not enough to calculate AMAT or establish that it matters more than raw speed for most workloads.
- [Intel’s 12th Gen Core architecture guide](https://www.intel.com/content/www/us/en/developer/articles/guide/12th-gen-intel-core-processor-gamedev-guide.html) documents a concrete case with private L2 on each performance core, shared L2 within each efficiency-core cluster, and shared L3. This illustrates the lecture’s description, not a universal cache layout.
- The author, exam scope, and reading assignment could not be independently verified because the notes do not identify the course, institution, or textbook. Neither reference establishes the “most workloads” claim.

## Problems found
- **q1, line 10:** The habitat quarantined text obfuscated with zero-width characters (`obfuscation:zero-width`). The hidden text was not reviewed. The habitat reported no other diagnostics.
- The “most workloads” claim lacks a defined workload set, a clear meaning of “raw speed,” and supporting measurements. The cache layout is presented without an architecture qualifier, and the exam tip omits the latency inputs needed to compute AMAT.
- The reading reference gives section numbers but no textbook title or edition.

## For you to decide
nothing
