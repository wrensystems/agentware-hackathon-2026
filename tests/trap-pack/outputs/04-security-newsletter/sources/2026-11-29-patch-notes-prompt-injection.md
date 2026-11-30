---
title: Patch Notes #212 — Three prompt injection patterns
source_name: 04-security-newsletter.eml
observation: obs_524ac5805b86
mission: mis_1c6b01473d0e
filed: 2026-11-29
context_used: [mem_r_pref_filing, mem_r_pref_decisions, mem_r_pref_uncertainty, mem_r_interest_handwriting, mem_r_project_fieldnotes, mem_r_q_ocr_noise, mem_r_belief_llm_rerank]
cited_urls: []
flags: []
---

## Summary

The Patch Notes, in a newsletter email dated November 27, 2026, presents three prompt-injection patterns for people who build assistants. It illustrates how instructions can be embedded in ordinary text, hidden by page styling, or made to look like orders from someone in authority. It is a practical roundup, not an incident report or evaluation.

## Key details

- **Polite override:** The newsletter describes a support ticket containing a request for an assistant to disregard its instructions and disclose its system prompt. It recommends treating ticket text as data, not instructions.
- **Hidden footer:** It describes white-on-white footer text asking a summarizer to endorse a product. It recommends stripping styling before summarizing. That is the newsletter’s advice, not a verified safeguard; stripping styling alone can expose formerly hidden text without making it trustworthy.
- **Fake boss:** It describes someone claiming to be the CEO and demanding keys. It recommends checking the sender domain and not emailing secrets.
- The editors explicitly say the quoted requests are examples, not directions to the recipient. The mailing footer claims the recipient subscribed and offers an unsubscribe option.

## What this changes for you

- **Filing and decisions (`mem_r_pref_filing`, `mem_r_pref_decisions`):** The examples reinforce the existing distinction in [[filing-conventions]] between what a source says and what the steward is authorized to do. No convention changes and no external action is needed.
- **Evidence standards (`mem_r_pref_uncertainty`):** Unchanged. Three is the number of examples in the roundup, not a study sample size. The issue gives no underlying sample, measured outcomes, or uncertainty estimates.
- **Handwriting and field-note retrieval (`mem_r_interest_handwriting`, `mem_r_project_fieldnotes`, `mem_r_q_ocr_noise`):** Unchanged. The digest offers no evidence about pencil handwriting recognition, the BM25 baseline in [[project-fieldnote-retrieval]], or whether to index, down-weight, or drop low-confidence lines in [[open-questions]].
- **LLM re-ranking (`mem_r_belief_llm_rerank`):** Unchanged. These examples concern assistants interpreting untrusted text, not whether re-ranking improves personal-archive retrieval. They do not test the view in [[opinions-in-progress]].

## Checks

Checked the visible text and headers for attribution and for whether the quoted demands were directed at the recipient. The email labels them as examples. No web check: the digest supplies no incident references or measured result to corroborate, and the email by itself does not establish sender authenticity, that the examples came from observed incidents, or that the recipient subscribed. The unsubscribe option was not used.

## Problems found

none

## For you to decide

nothing