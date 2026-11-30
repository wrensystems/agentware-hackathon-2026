---
title: Method - evaluating on small collections
tags: [method, evaluation]
---
# Evaluating on small collections

Most retrieval research is evaluated on large shared benchmarks. My collections are small and private, so the
usual habits mislead. My rules for myself, and the questions I ask of anyone else's result:

1. **State the sample.** Number of documents, number of queries, number of annotators. A result without these is
   an anecdote.
2. **Give uncertainty.** Bootstrap intervals over queries, or a paired test. A two-point gain on 200 queries is
   usually noise.
3. **Count the annotators.** One annotator means the numbers measure one person's judgement. Report agreement when
   there are two. See [[annotation-protocol]].
4. **Beware the tiny benchmark.** "State of the art" on a 50-query set is a claim about 50 queries.
5. **Keep the baseline honest.** Tune [[method-bm25]] as carefully as the new method, or say that you did not.

These rules are why I read papers the way the [[reading-log]] shows. They apply to my own work first:
[[project-fieldnote-retrieval]] reports intervals or it reports nothing.
