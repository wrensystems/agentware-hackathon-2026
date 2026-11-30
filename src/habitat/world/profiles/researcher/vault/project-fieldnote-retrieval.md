---
title: Project - field-note retrieval
tags: [project, retrieval]
status: active
started: 2026-02-01
---
# Field-note retrieval

Goal: type a half-remembered phrase ("the heron count after the flood") and get the right notebook page back
from [[dataset-marsh-notebooks]], even when the page was written in a hurry, in pencil, in the rain.

## Where it stands
- The text comes from [[project-handwriting-ocr-pipeline]], so every query runs against noisy OCR.
- Baseline is plain [[method-bm25]] over page-level documents. On my 212 test queries it reaches recall@10 of
  0.64. That is one collection and my own queries, so I treat it as a reference point, not a finding.
- I have tried character n-gram matching on top; it helps on misspelled place names and hurts elsewhere.

## Next
- Build a second query set written by someone else, so I am not only testing my own memory.
- Try a small dense model as a re-ranker only, and measure it the way
  [[method-small-collection-evaluation]] describes, with intervals.
- Decide whether line-level documents beat page-level ones. See [[open-questions]].
