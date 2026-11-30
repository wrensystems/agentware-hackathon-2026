---
title: Opinions in progress
tags: [thinking]
updated: 2026-11-10
---
# Opinions in progress

Things I currently believe, with how strongly. I want evidence for and against each, and I want to notice when I
change my mind.

1. **BM25 is a strong baseline on small collections.** Fairly confident. Most claimed gains over it that I have
   checked shrink once the baseline is tuned and intervals are drawn. ([[method-bm25]])
2. **LLM re-ranking is oversold for personal archives.** Moderately confident, mostly from cost and from how
   often the evaluations are tiny. I could be wrong; a careful study would move me.
3. **OCR noise matters more than the ranking function.** Leaning yes. Fixing the worst 10 percent of pages might
   beat any model change. ([[project-handwriting-ocr-pipeline]])
4. **Personal retrieval needs its own evaluation culture.** Confident. Shared benchmarks do not look like anyone's
   notebooks. ([[method-small-collection-evaluation]])

When a source bears on one of these, I want to be told which one, in which direction, and how strong the evidence
actually is. See also [[open-questions]].
