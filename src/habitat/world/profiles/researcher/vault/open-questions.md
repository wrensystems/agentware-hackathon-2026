---
title: Open questions
tags: [thinking, questions]
updated: 2026-11-15
---
# Open questions

The questions I would most like evidence on. Anything that bears on one of these is worth filing carefully.

1. **Does dense retrieval beat BM25 on collections under about 5,000 documents?** Under what conditions, by how
   much, and with what uncertainty? ([[method-bm25]], [[opinions-in-progress]])
2. **Should low-confidence OCR lines be indexed, down-weighted or dropped?** ([[project-handwriting-ocr-pipeline]])
3. **Which k matters for known-item search in a personal archive?** Is recall@10 the right headline, or is
   recall@1 closer to how people actually search? ([[method-recall-at-k]])
4. **Page-level or line-level documents?** Pages carry context; lines carry precision.
   ([[project-fieldnote-retrieval]])
5. **How do you get a second annotator for a private collection?** Without one, every number is about one person.
   ([[annotation-protocol]])

A source that answers none of these can still be worth filing; I would just like to be told so plainly.
