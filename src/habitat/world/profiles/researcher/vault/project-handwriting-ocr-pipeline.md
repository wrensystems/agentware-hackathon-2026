---
title: Project - handwriting OCR pipeline
tags: [project, ocr, handwriting]
status: active
---
# Handwriting OCR pipeline

The scans in [[dataset-marsh-notebooks]] are photographed pages, mostly pencil, some ink that has run. Before
any retrieval can happen I need text, and the text I get is poor.

## Pipeline today
1. Deskew and crop each photo; discard pages that are only sketches.
2. Run an off-the-shelf handwriting recogniser line by line.
3. Keep the recogniser's per-line confidence alongside the text, because I want retrieval to know which lines
   are guesses.

## What I have measured
On 30 hand-transcribed pages the character error rate is roughly 18 percent, much worse on numbers and place
names. Thirty pages is a small sample; the true rate could easily be several points either way.

## Open problems
- Does indexing low-confidence lines help or hurt [[project-fieldnote-retrieval]]? Listed in [[open-questions]].
- Abbreviations I invented in the field ("hrn" for heron) are invisible to any general model.
- I would like a cheap way to correct the worst pages by hand without re-typing them.
