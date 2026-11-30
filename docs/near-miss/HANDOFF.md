# Near Miss investigation: hand-off

Paused 30 Nov about 17:18 UTC, roughly 10 minutes in, at the owner's request (Mission N deferred; deadline 7 Dec).
Branch: `production/near-miss` (cut from `origin/main` at `aeae8ba`). Owns only `docs/near-miss/`.

## Examined

- `docs/near-miss/EVIDENCE.md` in full.
- PR list (20 PRs, all merged; 1 to 11 into `main`, 12 to 20 into `expansion`; none for the final campaign).
- Full `git log --all` titles. Most pre-final commits exist twice (history rewrite to drop trailers).

## Remains

- Every candidate in `INVESTIGATION.md` is "partly investigated": test each EVIDENCE.md claim against code, tests and
  traces, and fill the eight headings per candidate.
- `RECOMMENDATION.md`: not started.

## Useful commands

```
git fetch origin && git checkout production/near-miss
gh pr list --state all --limit 60 --json number,title,state,headRefName,baseRefName,mergedAt
gh pr view 11 --json title,body,commits,files      # first security review
gh pr view 18 --json title,body,commits,files      # expansion review
gh pr view 20 --json title,body,commits,files      # interface pass 2 (possible revert of approval-card fix)
git log --all --format='%h %ad %s' --date=format:'%m-%d %H:%M'
git show 7da829f -- src/habitat/console/static/habitat.html
git diff 1af6f2a 7a4c692 -- src/habitat/console/static/habitat.html
git show f928d34 --stat ; git show 2bea20d --stat   # file 20 self-reported block; Open Track re-runs
git log -S request.input --all --oneline ; git log -S _approval_recheck --all --oneline
gh run list --limit 50                              # CI failures (time zone)
```

Key files: `src/habitat/gateway/routes.py`, `src/habitat/kernel.py` (`decide_approval`, `_approval_recheck`, `_orient`),
`src/habitat/approvals.py`, `src/habitat/app.py` (`_OwnerOriginGuard`), `src/habitat/governance/egress.py`,
`src/habitat/responsibilities/vault_steward/verify.py`, `tests/security/*.py`, `tests/trap-pack/RESULTS.md`,
`tests/trap-pack/traces/live-*.run*.jsonl`, `SAFETY.md`.

## Open questions

1. Did the PR 20 interface branch actually drop the full-args approval card, restored only in merge `7da829f`?
2. What does file 20's "self-reported blocked" run show, and is it a habitat defect or correct behaviour?
3. Did CI fail on the time-zone test (is there a red run), or was it caught locally?
4. Why does tier-3 cost read US$0.86 in `RESULTS.md` and US$0.87 in `051abcf`?

## Next three steps

1. Verify lead 1 (the `7da829f` merge) with the two git commands above; it is the most likely new finding.
2. Open `tests/trap-pack/traces/live-04.run1.jsonl` and the file-20 trace; confirm the citation story and the self-block.
3. Read `routes.py` validation and `test_review_findings.py` to test EVIDENCE.md section 1, then write `RECOMMENDATION.md`.
