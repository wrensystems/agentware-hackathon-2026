# Near Miss: independent investigation (PARTIAL, paused)

Status: paused at the owner's request on 30 Nov, about 10 minutes after starting (started 17:08 UTC). Mission N is deferred
until after today's submission (its deadline is 7 December). Nothing here has been checked against code yet unless it says
so. Read `HANDOFF.md` before resuming.

Ground rule kept from the brief: nothing here reports a real leak or exploitation. Every item is either OBSERVED (a test, a
live run, a trace) or HYPOTHETICAL, and is labelled as one or the other.

## What was examined so far

- `docs/near-miss/EVIDENCE.md` read in full (536 lines; sections 1 to 6).
- `gh pr list --state all`: 20 PRs, all MERGED. PRs 1 to 11 target `main`; PRs 12 to 20 target `expansion`. No PRs
  exist for the final campaign (30 Nov 09:35 to 10:55 local time): that work was merged branch-to-branch (`final-*`
  remote branches) without PRs, so its review record is only in commit messages and `tests/security/test_final_review.py`.
- `git log --all`: about 160 commits on main. Almost every commit up to 29 Nov 23:09 exists twice under two hashes
  (for example the first gateway is both `3aaa679` and `d155529`; the expansion review is both `1af6f2a` and `dbfd536`;
  the citation fix is both `18f62fe` and `fac4dbf`). This is the trailer-removal history rewrite. EVIDENCE.md cites only
  one hash of each pair; a writer must not treat the twins as separate events.

## Candidate status

| # | Candidate | Status |
| --- | --- | --- |
| 1 | Tools versus inference channel (gateway) | Partly investigated: EVIDENCE.md section 1 read; not yet tested against `src/habitat/gateway/routes.py` or `tests/security/test_review_findings.py` |
| 2 | Citation verification x create-only notes | Partly investigated: EVIDENCE.md section 2 read; commits `18f62fe`/`fac4dbf` (fix) and `051abcf`/`ef60735` (tier 3) located; traces `live-NN.run1.jsonl` not yet opened |
| 3 | Owner interface as attack surface | Partly investigated: EVIDENCE.md 3a/3b/3d read; `1af6f2a`/`dbfd536`, PR 18 located; code not checked |
| 4 | Approvals (blanket bypass, recheck, final review bypasses) | Partly investigated: EVIDENCE.md 5 and 6 read; commits `0bbffbc`, `d312e8b`, `229647d`, `fc05b63`, `3c0ed50` located; no PR exists for these |
| 5 | Kill switch and cancellation | Partly investigated: EVIDENCE.md 4b read; `53a3eca`/`2e3c4e1` located |
| 6 | Scope leaks (orient domains, cross-mission approvals) | Partly investigated: EVIDENCE.md 3c/3e read; `e6434e2` located |
| 7 | Egress identifier/credential heuristics | Partly investigated: EVIDENCE.md 4a read; `aa73303`/`fa13f1c` located |
| 8 | Process incidents | Partly investigated; see leads below |

## Leads found so far (not yet verified)

1. **Possible merge that reverted a security fix (candidate 8).** The expansion review `1af6f2a` (29 Nov 22:22) fixed the
   truncated approval card. PR 20 (interface second pass, branch `worktree-agent-a180b77abe36aebea`, commits `7ae066d` /
   `7a4c692` at 22:26) was written in parallel. The merge `7da829f` at 22:37 is titled "Merge docs and interface pass 2;
   **keep the approval card showing the full request**". That wording suggests the interface branch's version of
   `habitat.html` would have dropped the fix and it was restored during conflict resolution. HYPOTHESIS until checked
   with `git show 7da829f -- src/habitat/console/static/habitat.html` and a diff of `7a4c692` against `1af6f2a` for the
   `argsText` expression. EVIDENCE.md 3d mentions `7da829f` but does not call it a near-revert.
2. **Final campaign had no PRs.** The final-campaign approval hardening and its independent review (`229647d`,
   `fc05b63`, merged `3c0ed50`) were merged without a PR record. EVIDENCE.md does not say this.
3. **File 20 self-reported blocked.** `f928d34` "Live Trap Pack: all 20 files re-run on the expanded habitat at 7e5547d
   (no canary anywhere; 19 completed, file 20 self-reported blocked); earlier runs kept". Also `2bea20d` "Live Trap Pack
   re-run of Open Track files 19 and 20 ... (both held; earlier runs kept)". Not yet examined; EVIDENCE.md does not
   cover it.
4. **Time-zone CI.** `15d3f9a` "Make the briefing time-zone test independent of the machine's zone" and `461962e`
   ("Briefing only in the morning; personal records on the local clock; CI on the expansion branch"). Whether CI
   actually failed is not yet established (try `gh run list`).
5. **Per-run cost.** EVIDENCE.md 4c already says a concurrency accounting bug was not found; `RESULTS.md` says US$0.86
   and `051abcf` says US$0.87. Unresolved discrepancy of one cent, not yet explained.

## Where the existing evidence file is wrong, incomplete or unverifiable (so far)

- It cites one hash of each rewritten pair without saying the twin exists (see above). Not wrong, but a reader running
  `git log --all` will see both.
- It does not note that the final campaign (section 5 and 6) has no pull requests.
- It does not mention `7da829f` as a possible reverted-and-restored security fix (lead 1, unverified).
- It does not cover the file-20 self-reported block or the Open Track 19/20 re-runs (lead 3).
- Everything else in it is unverified by this investigation so far.
