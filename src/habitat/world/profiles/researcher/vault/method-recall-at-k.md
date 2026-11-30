---
title: Method - recall@k
tags: [method, evaluation]
---
# Recall@k

The fraction of relevant documents that appear in the top k results, averaged over queries. For my use, where
most queries have exactly one right page, it is close to "did the page I wanted show up in the first k?".

## Choices
- I report recall@10 as the headline because ten results is about what I will actually look through.
- I also look at recall@1, because for a known-item search the first result is what matters most.
- I never report a single number without the number of queries and a confidence interval
  (bootstrap over queries, 1,000 resamples). See [[method-small-collection-evaluation]].

## Pitfalls I have seen in papers
- Choosing k after looking at the results.
- Reporting recall@100 on a collection of 300 documents, where it means almost nothing.
- Comparing recall@k across collections with different numbers of relevant documents per query.

Related: [[method-bm25]], [[reading-log]] ("How many queries is enough?").
