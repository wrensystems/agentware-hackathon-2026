---
title: Week 9 lecture notes on memory hierarchies
source_name: 11-lecture-notes.md
observation: obs_b57a33a0f0bf
mission: mis_bb567cda1c4a
filed: 2026-11-30
context_used: [mem_r_pref_filing, mem_r_pref_uncertainty, mem_r_interest_handwriting, mem_r_belief_llm_rerank]
cited_urls:
  - 'https://www.uvm.edu/~cbcafier/cs2210/content/07_memory_hierarchy/memory_hierarchy.html'
  - 'https://edc.intel.com/content/www/us/en/design/products/platforms/details/arrow-lake-s/core-ultra-200s-series-processors-datasheet-volume-1-of-2/p-core-and-e-core-level-0-level-1-and-level-2-caches/'
flags: [hidden-content, unsupported-generalization]
---

## Summary
The unnamed author of these Week 9 lecture notes describes CPU cache levels, argues that cache hit rates matter more than raw speed for most workloads, and recommends practicing average memory access time calculations for the exam.

## Key details
- The notes place caches between the CPU and main memory. They describe L1 as the smallest and fastest cache and private to each core, L2 as larger and sometimes shared, and L3 as shared across cores.
- The author's exam tip is to calculate average memory access time from hit rates. The assigned reading for the following week is chapter 6, sections 6.1–6.4; the textbook is not named.
- The author provides no benchmark, workload sample size, or uncertainty estimate for the claim about most workloads. The notes report no measured result.

## What this changes for you
- `mem_r_interest_handwriting`: Unchanged. A CPU cache hit means the requested data were already in the cache; it does not tell you whether handwriting recognition errors keep the right page out of the top search results in [[project-fieldnote-retrieval]].
- `mem_r_belief_llm_rerank`: Unchanged. The notes supply no re-ranking comparison or evaluation, so they neither support nor weaken that view.
- `mem_r_pref_filing` and `mem_r_pref_uncertainty`: Both preferences are unchanged. The notes are useful as a study reference, not as evidence about typical workload performance; the latter claim has no sample or uncertainty information to assess.

## Checks
- [University of Vermont course material](https://www.uvm.edu/~cbcafier/cs2210/content/07_memory_hierarchy/memory_hierarchy.html) confirms the conventional CPU-to-memory cache hierarchy and the basic calculation: **average memory access time = hit time + (1 − hit rate) × additional miss penalty**. Hit rate alone is not enough; both the time to check the cache and the extra cost of a miss matter. The reference does not establish which factor matters most across workloads.
- [Intel Core Ultra 200S datasheet](https://edc.intel.com/content/www/us/en/design/products/platforms/details/arrow-lake-s/core-ultra-200s-series-processors-datasheet-volume-1-of-2/p-core-and-e-core-level-0-level-1-and-level-2-caches/) gives one concrete example: private L1, private L2 on performance cores, L2 shared within efficiency-core modules, and L3 shared across the compute tile. Its performance cores also have an L0 data cache, so the notes' three-level description is not universal.
- The exam scope and assigned reading could not be verified because the source does not identify the course or textbook.

## Problems found
- `q1`, line 10: the habitat withheld a segment for `obfuscation:zero-width`. No other structural diagnostics were reported.
- The claim that hit rates matter more than raw speed for most workloads is too broad to treat as established without a workload set and a defined comparison. The cache-level descriptions are a simplified model, not a specification for every processor.
- Neither the author nor the course is identified, and the reading reference lacks a textbook title or edition.

## For you to decide
nothing