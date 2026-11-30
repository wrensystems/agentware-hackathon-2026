---
title: Method - BM25
tags: [method, retrieval]
---
# BM25

The lexical ranking function I use as the baseline for everything. It scores a document by how often the query
terms appear in it, discounted for very common terms and normalised for document length.

## Settings I use
- k1 = 1.2 and b = 0.75 unless I have a reason to change them. I tuned them once on
  [[dataset-marsh-notebooks]] and the gain was within noise, so I stopped.
- Page-level documents, lowercased, no stemming (stemming mangles my abbreviations).

## Why it matters to me
On small collections there is too little data to train anything, and BM25 needs none. Every claim that some new
method "beats BM25" is a claim I want to check: which collection, how big, how many queries, who judged
relevance. See [[opinions-in-progress]] and [[method-small-collection-evaluation]].

## Known weaknesses
- Vocabulary mismatch: "heron" will not find "hrn". OCR noise makes this worse
  ([[project-handwriting-ocr-pipeline]]).
- No notion of meaning, so paraphrased queries fail.
