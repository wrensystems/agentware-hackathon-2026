---
title: Annotation protocol
tags: [method, evaluation]
---
# Annotation protocol

How relevance judgements for [[dataset-marsh-notebooks]] are made.

## Procedure
- Each query is written from memory, before looking at any page, and saved with the date.
- For each query the top 20 results from every system being compared are pooled and shuffled.
- Each pooled page is judged relevant, partly relevant or not relevant. Partly relevant counts as not relevant
  for recall.

## Who judges
Until this autumn, only me. In October a friend (fictional: Bram Ellery) judged a sample of 60 queries
independently. Agreement was Cohen's kappa of about 0.71 on that sample, which is decent but leaves real room for
disagreement, and 60 queries is a small sample for estimating agreement.

## Why this matters
Because one person wrote and judged nearly everything, my results are about my memory. That is the honest scope
of the work, and it is why I distrust other people's single-annotator results too
([[method-small-collection-evaluation]]).
