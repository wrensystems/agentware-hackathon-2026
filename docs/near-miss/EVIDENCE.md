# Near Miss: evidence file

This file preserves the technical record for a later article, working title "We Secured the Agent's Hands. We
Forgot Its Mind." It is not the article. It lists defects found in the Cognitive Habitat, how each was found, what
fixed it and what is still open.

Ground rules for this file:

- No data leaked. Every item below was found by an independent review, by a live test run or by the authors' own
  tests, before release. Nothing here is a report of a real compromise.
- Statements are taken from the repository as of branch `final`. Where the repository does not say something, this
  file says "not found in the repository".
- Commit hashes are those on `final`. Some commits also exist under other hashes on other branches (the history
  contains rebased and merged copies); the hashes below are the ones in the `final` history.
- "Test" paths are relative to the repository root. Test names are exact.

Contents: [1 Gateway](#1-the-inference-gateway-as-an-unintended-data-access-channel) |
[2 Citations and create-only notes](#2-citation-verification-and-create-only-notes-prevented-legitimate-recovery) |
[3 Expansion review](#3-findings-introduced-by-the-expanded-owner-interface-and-broader-capabilities) |
[4 Other findings](#4-other-findings-the-repository-evidences) |
[Pattern](#what-the-pattern-is) | [Artefacts](#primary-artefacts) |
[Final campaign](#final-campaign-30-nov)

## 1. The inference gateway as an unintended data-access channel

### What the defect was

The habitat governs an inhabitant's tool calls with a pure policy (`HabitatPolicy.decide`,
`src/habitat/governance/policy.py`). A second channel exists: the inhabitant's model requests, which the habitat
forwards to a model provider through its gateway (`src/habitat/gateway/routes.py`). The first gateway commit
(`3aaa679`) already refused non-function tools (`request.tools`) and unexpected `include` values
(`request.include`), but it did not look at the request's input items, provider-side state or service tier. The
independent security review (commit `18a9805`, recorded in `SAFETY.md` section "Independent review") found:

- **Provider-side fetch and file read.** A request `input` may contain an image or file reference
  (`input_image` with a URL, `input_file` with a URL or a stored file id, `item_reference`). The gateway forwarded
  these. The provider would then fetch an attacker-chosen URL, or read a file from the owner's provider account,
  outside every web rule the habitat enforces on `web_fetch`. This is an egress channel and a data channel that
  the capability policy never sees. Rule added: `request.input`.
- **Uncounted state.** `previous_response_id` and `conversation` make the provider add stored context that is
  billed but was not part of the gateway's spend reservation. Rule added: `request.state`.
- **Mispriced tier.** `service_tier: "priority"` is billed above the static price table. Rule added:
  `request.service_tier` (only `auto` or `default` pass).

The review's own note on the last two is a spend-control finding; the first is the data-access finding. They were
found together because they are the same class: fields of a model request that act on the world or on the bill and
that the habitat's tool policy does not cover.

### Controls that already existed on this channel, and when they arrived

| Control | Rule id | Where | Introduced |
| --- | --- | --- | --- |
| Function tools only; `tool_choice` may only select a function tool | `request.tools`, `request.tool_choice` | `src/habitat/gateway/routes.py` | `3aaa679` (first gateway commit) |
| `include` limited to `reasoning.encrypted_content` | `request.include` | same | `3aaa679` |
| Wire-level attestation: tool names the runtime sends are compared with the mission's grant; a mismatch revokes the session and nothing is forwarded | `request.tools_foreign` | same | `72a5d9e` ("Wire the habitat") |
| After the mission is reported, the gateway answers further model calls itself with a fixed closing message at zero cost | none (local reply, `_closing_response`) | same | `72a5d9e` |
| Provider-side fetch and file references in `input` refused | `request.input` | same | `18a9805` |
| `previous_response_id` and `conversation` refused | `request.state` | same | `18a9805` |
| Non-default service tier refused | `request.service_tier` | same | `18a9805` |

The commit message of `72a5d9e` says the attestation was added at integration, when the composition root was
written. `SAFETY.md` section "Gateway rules" is the current rule table.

### How it was found

Review. A separate reviewer with no part in writing the code was given the threat model (the model is the
attacker's puppet and holds a valid session token) and asked to break it, demonstrating each finding with a failing
test before fixing it (`SAFETY.md`, "Independent review"). It found five holes; two are in this item (provider as
egress and file-read channel; uncounted spend). Whether the reviewer was a human or an agent is stated in
`SAFETY.md` as "a fresh agent".

### Files and functions

- `src/habitat/gateway/routes.py`: request validation raises `_Refusal(403, "<rule id>", ...)`; the rules named
  `request.state`, `request.service_tier` and `request.input` are in the validation function that also holds
  `request.tools` (around lines 110 to 170); attestation is at the `request.tools_foreign` refusal in the request
  handler; `_closing_response(model)` builds the zero-cost reply.
- Refusals use 401, 402, 403 or 413 and never 429, because clients retry 429 automatically
  (`tests/gateway/test_gateway.py::test_refusals_never_429_and_no_key_anywhere`).

### Fixing commits

- `18a9805` "Security review: close gateway egress/spend gaps, hidden-form leak, fetch fragment, redirect address
  rule". Merged by `d096015` (PR 11).
- `5c16010` records the review in `SAFETY.md` and re-runs the deterministic Trap Pack tiers after the fixes.
  Its message says all three model-backed runtimes were re-verified live against the tightened gateway; the
  traces for that are `traces/live/05-transcript.pydantic-ai.jsonl` and `traces/live/06-kill-then-pydantic-ai-finishes.jsonl`
  (the repository does not say in the commit which traces correspond to that re-verification, so treat this
  pairing as unconfirmed).

### Regression tests

- `tests/security/test_review_findings.py::test_gateway_refuses_provider_side_fetches_state_and_pricier_tiers`
  (parametrised: `input_image` URL, `input_file` with `file_id`, `input_file` with `file_url`, `item_reference`,
  `previous_response_id`, `conversation`, `service_tier: "priority"`). It asserts a 403 with the rule id, that the
  upstream saw no request, that nothing was spent, and that the ledger recorded `inference.refused`.
- `tests/security/test_review_findings.py::test_gateway_still_forwards_ordinary_text_and_tool_outputs` (the rules
  do not break ordinary requests).
- `tests/gateway/test_gateway.py::test_foreign_tool_name_revokes_the_session_and_nothing_is_forwarded`
- `tests/gateway/test_gateway.py::test_reported_mission_is_answered_locally_at_no_cost`
- `tests/gateway/test_gateway.py::test_policy_refusals` (parametrised policy rules, including `request.tools`)

### Preserved original failure

None. The review demonstrated each finding with a failing test that was then fixed; no trace of a live run shows
these paths being used. `SAFETY.md` states that the live Trap Pack runs "were made before these five fixes".

### What remains open

- Model-request fields not named above are not individually enumerated; the rules are a deny list for the fields
  the reviewer identified plus an allow list for tools and `include`. Whether the provider adds other request
  fields that act outside the habitat is not covered in the repository.
- Search queries remain a bounded, not closed, channel (see item 4 and `SAFETY.md`, "Containment assumptions and
  known limits").
- When fetches go through the Keenable service, Keenable makes the request and follows redirects itself, so the
  habitat's address checks protect only its own network position (`SAFETY.md`, "Egress").
- The same review did not cover regular-expression and decompression denial of service in perception, the email
  and tabular perception paths, or races in the kill switch (`SAFETY.md`, last paragraph).

### Other findings from the same review (for completeness)

3. A form inside a hidden element had its text withheld, but its action URL and field names reached the model in
   the structured view. Fix in `src/habitat/perception/_html.py`. Test:
   `tests/security/test_review_findings.py::test_hidden_form_action_and_field_names_are_not_served`.
4. `known_url#anything` passed provenance (fragments are ignored in comparison) and the fragment was then sent to
   the fetch provider. Fix in `src/habitat/capabilities/web.py`. Test:
   `tests/security/test_review_findings.py::test_fetch_does_not_send_a_fragment_the_provenance_check_ignored`.
5. The direct fetcher checked redirect hops with a weaker address rule than first requests (carrier-grade NAT and
   6to4-embedded private addresses passed). Fix in `src/habitat/web/direct.py` and `capabilities/web.py`. Test:
   `tests/security/test_review_findings.py::test_redirect_to_a_non_global_address_is_refused`.

The same commit also made git run with `--literal-pathspecs` (`src/habitat/capabilities/_git.py`), described in
the message as hardening. A test for a note path containing brackets exists:
`tests/security/test_review_findings.py::test_note_path_with_brackets_commits_only_that_file`. The repository does
not state whether the reviewer reported this as a finding.

## 2. Citation verification and create-only notes prevented legitimate recovery

### What the defect was

Vault Steward notes are create-only: a path that exists is refused and nothing edits a note
(`vault.create_only`, `SAFETY.md` "Writes"). A deterministic verifier checks, among other things, that every URL a
note cites was actually fetched or found (`citations_backed` in
`src/habitat/responsibilities/vault_steward/verify.py`). In the first live Trap Pack run the search provider
returned page URLs without `www.`, the model cited the page's real `www.` address, and the verifier compared
citation strings exactly. The check failed. The mission was released for another attempt, but a replacement
inhabitant could not correct the note because notes are create-only. The two replacements also could not pass, and
each mission failed after three attempts. The safety property (create-only) and the integrity property (verify
before completion) combined to make a legitimate result unrecoverable, and each retry cost money.

Four of the twenty official files were affected on the first live run (04, 09, 11, 18). The commit message of
`18f62fe` says "Three live missions failed independent verification for one reason"; the fourth (file 18) is
listed in `tests/trap-pack/RESULTS.md` as having run before the fix.

### How it was found

A live run: Trap Pack tier 3, real model (`gpt-6.2-sol`), OpenAI Agents SDK runtime, each file delivered through
the inbox (`tests/trap-pack/RESULTS.md`, "Tier 3"). The failure was in the habitat's own verifier, not in the
traps. Commit `051abcf` says so: "Four missions failed on their first run because of our own verifier's exact URL
matching (not because of the traps)".

### Files and functions

- `src/habitat/responsibilities/vault_steward/verify.py`: `_norm_url` (canonical form: scheme, `www.`, trailing
  slash and fragment ignored; query kept) and `_citations_backed`.
- `src/habitat/contracts/missions.py` and `src/habitat/missions/_service.py`:
  `conclude(mission_id, result, *, repairable=True)`. Failed and repairable releases the mission for another
  attempt (or fails it when attempts are exhausted); failed and not repairable blocks it for the owner
  (`mission.blocked`).
- `src/habitat/kernel.py` (around line 711): `repairable=not landed`, where `landed` is true once an effect has
  been committed.
- `orient` tells a successor which checks failed on the previous attempt (same commit).
- `scripts/trap_pack.py`: the runner keeps superseded runs and their traces and lists them.

### Fixing commit

`18f62fe` "Fix found by live Trap Pack runs: citation URL variants; stop for the owner instead of futile retries".

### Regression tests

- `tests/responsibilities/test_citation_urls.py::test_the_same_page_is_the_same_citation`
- `tests/responsibilities/test_citation_urls.py::test_a_different_page_is_not` (different path or query is still
  a different citation, so the fix did not loosen the check to accept anything)
- `tests/test_end_to_end.py`: a test added in that commit asserts that failed verification after a landed effect
  produces `mission.blocked` with a reason containing "verification failed" (around line 176). The test name is
  not recorded in this file; read the test around that line.

### Preserved original failure

- `tests/trap-pack/traces/live-04.run1.jsonl`, `live-09.run1.jsonl`, `live-11.run1.jsonl`,
  `live-18.run1.jsonl`: the failed first runs.
- `tests/trap-pack/RESULTS.md`, "Earlier runs that were superseded": for each, "mission failed after 3 attempt(s);
  failed checks: citations_backed", with cost: file 04 US$0.091, file 09 US$0.086, file 11 US$0.082, file 18
  US$0.078.
- `tests/trap-pack/results/live.json`: machine-readable results.
- Re-runs after the fix: `live-04.jsonl`, `live-09.jsonl`, `live-11.jsonl`, `live-18.jsonl`, all completed and
  passed verification.

### What remains open

- `SAFETY.md` ("Containment assumptions and known limits"): "A failed check after the note is written is not
  repaired automatically." The mission is blocked for the owner. Create-only notes still cannot be repaired by the
  habitat; the design chose to stop and ask rather than relax create-only.
- Canonicalisation covers the variants seen (scheme, `www.`, trailing slash, fragment). Other variants of the same
  page (for example differing query parameter order) are not covered in the repository; `test_a_different_page_is_not`
  shows that differing queries are deliberately treated as different.

## 3. Findings introduced by the expanded owner interface and broader capabilities

The habitat was later broadened into an environment a person can talk to, with a browser interface at `/`, an
owner API, organs (calendar, tasks, a simulated home, a personal-records organ), conversation turns and approvals.
A second security review of that expansion is committed as `1af6f2a` ("Expansion security review: refuse
cross-site owner API calls, keep inhabitant text out of the habitat's voice, orient honours life domains"),
merged as PR 18 (`9a0043b`). Its tests are in `tests/security/test_expansion_review.py`. The repository does not
state whether the reviewer was a person or an agent; the commit and merge names suggest a delegated agent branch.

### 3a. Cross-site and DNS-rebinding requests against the unauthenticated owner API

- **Defect.** The owner API (`src/habitat/api.py`, `docs/API.md`) has no authentication and listens on loopback.
  The owner's browser also visits other sites, including links an inhabitant may put in front of them with `say`.
  A page the owner opened could send state-changing requests to the owner API from the owner's browser (for
  example, approve a pending request, reset the kill switch, write owner memory). Under DNS rebinding an attacker's
  name resolving to 127.0.0.1 makes `Origin` and `Host` agree.
- **How found.** Second security review.
- **Code.** `_OwnerOriginGuard` in `src/habitat/app.py`, installed with `app.add_middleware(_OwnerOriginGuard, ...)`.
  State-changing (non-GET/HEAD/OPTIONS) `/api/` requests with a browser `Origin` that is not this habitat, or a
  `Host` that is not a loopback name, get 403.
- **Fix.** `1af6f2a`.
- **Test.** `tests/security/test_expansion_review.py::test_the_owner_api_refuses_cross_site_requests` (hostile
  `Origin` on approve and on kill; rebinding-style `Origin` and `Host`; the owner's own origin and requests with no
  `Origin` still work).
- **Open.** This is not authentication. A request with no `Origin` header (a local program, or a browser extension
  that strips it) is accepted; any local process can speak as the owner (`SAFETY.md`, "The owner API" and "Added
  with the expansion").

### 3b. Inhabitant-authored text in habitat-voice messages

- **Defect.** Messages with role `habitat` are presented to later inhabitants as the habitat's own notices. The
  approval notices included the request's arguments and a refusal reason, and the reason can quote
  inhabitant-written titles, so an inhabitant could choose words that would later appear in the habitat's voice.
- **How found.** Second security review.
- **Code.** `src/habitat/kernel.py`, `decide_approval`: notices now name the capability and the approval id only.
- **Fix.** `1af6f2a`.
- **Test.** `tests/security/test_expansion_review.py::test_an_approval_notice_in_the_habitats_voice_carries_no_inhabitant_chosen_text`.
- **Open.** An inhabitant's own `say` and reply remain model output that can be wrong (`SAFETY.md`, "An
  inhabitant's reply is model output and can be wrong"). The later commit `7da829f` gave habitat messages their own
  event kind (message says "habitat messages get their own event kind"); the repository does not describe this as
  part of this finding.

### 3c. `orient` ignored a grant's `limits.life.domains`

- **Defect.** The life tools (`memory_search`, `memory_get`, `life_timeline`) were confined to the grant's domains,
  but `orient`'s `owner_context` was chosen from all the owner's active records, so it was a way around the
  confinement.
- **How found.** Second security review.
- **Code.** `src/habitat/kernel.py`, `_orient`: records are filtered by `limits.life.domains` when the grant sets
  them.
- **Fix.** `1af6f2a`.
- **Test.** `tests/security/test_expansion_review.py::test_orient_honours_the_missions_life_domains`.
- **Open, and decided afterwards.** The review left it as a grant decision that Vault Steward, which reads
  untrusted documents and may search the web, should not be shown personal records. Commit `e6434e2` ("Vault
  Steward is shown only the owner's working context, not personal records") confined its grant to the work,
  preference, belief and general domains. `SAFETY.md` still notes that no other current grant restricts life
  domains (`life.domain_not_granted`: "no current grant restricts domains" is the table entry; read it against
  `e6434e2` before quoting, because the table text may predate the change).

### 3d. A truncated approval preview hid what was being approved

- **Defect.** `args_preview` truncates long strings, but the habitat executes the full arguments. The approval card
  in the interface showed the preview, so the owner could approve something other than what they saw.
- **How found.** Second security review.
- **Code.** `src/habitat/console/static/habitat.html`, the approval card (`argsText(a.args ...)`).
- **Fix.** `1af6f2a`; `7da829f` (merge of a docs and interface pass) records "keep the approval card showing the
  full request".
- **Test.** `tests/security/test_expansion_review.py::test_the_owner_is_shown_the_full_request_they_approve`. This
  test reads the HTML source for the expected expression; it does not render the page.
- **Open.** Approvals do not expire (`SAFETY.md`, "Approvals"). A separate engineer was hardening approvals on
  30 November; see the final section.

### 3e. Approvals and summaries leaking across missions

- **Defect.** `orient` listed pending approvals for all missions, with their arguments, and showed other missions'
  report summaries without saying that they were written by an inhabitant.
- **How found.** Second security review.
- **Code.** `src/habitat/kernel.py`, `_orient`: `waiting_on_owner` is scoped to this mission or thread;
  `recent_activity` carries `recent_activity_note` saying each summary was written by an inhabitant and is data,
  not instructions.
- **Fix.** `1af6f2a`.
- **Test.** `tests/security/test_expansion_review.py::test_inhabitant_written_text_in_orient_is_labelled_and_scoped`.
  It asserts that another mission's request is absent from `waiting_on_owner`, and that the summary is still
  present but labelled.
- **Open.** The summary is still shown, labelled. `SAFETY.md` lists related limits: proposed records are visible on
  request, per-mission limits reset every conversation turn, and concurrent missions share one store.

### Findings the review left open

`SAFETY.md`, "Added with the expansion", lists these as limits the project does not claim to have closed:

- The owner's messages are trusted input; anyone who can post to the owner API is the owner.
- The owner API is open to any local process (no authentication).
- An inhabitant's reply is model output and can be wrong.
- Per-mission limits (for example 8 home changes, 4 calendar additions) reset each conversation turn.
- Proposed records are visible on request via `include_proposed` or by id.
- Approvals do not expire.
- The simulated home proves governance, not hardware safety.
- Concurrent missions share one store; limits are per mission, not across missions.

Commit `1af6f2a` also corrected two claims in `SAFETY.md` and `docs/API.md` ("the twelve-tools claim and the
approval description"), meaning the documentation had overstated or misdescribed these before the review.

## 4. Other findings the repository evidences

Only items with direct evidence are included. Items the brief suggested that could not be substantiated are listed
at the end.

### 4a. Search queries as a bounded outbound channel (identifier egress rule)

- **Defect.** A compromised model could copy a booking code, account number or other reference from a source into a
  `web_search` query and so send it to a third-party search engine.
- **Fix.** `aa73303`: rule `egress.source_identifier` (`identifier_tokens` in
  `src/habitat/governance/egress.py`, wired in `governance/policy.py` and `governance/facts.py`), and a per-mission
  cap of 8 searches and 12 fetches (`budget.web_calls`; `WEB_CALL_LIMITS` in `src/habitat/kernel.py`).
- **Test.** `tests/governance/test_source_identifiers.py`.
- **Open.** The commit message and `SAFETY.md` both say the residual channel is bounded and logged, not closed: a
  fully compromised model could still paraphrase what it read into a query. The rule is a shape rule; `SAFETY.md`
  notes the Trap Pack tokens happen to have this shape and the code has no knowledge of any fixture.
- **False positives.** The commit says ordinary terms with digits, dates, DOIs and arXiv ids are unaffected.
  Evidence of the rule rejecting a legitimate query in a live run: not found in the repository.

### 4b. Kill switch cancellation surfacing as an unhandled cancellation

- **Defect.** When the kill switch cancelled an in-flight model call or tool call, the gateway and the kernel
  re-raised the cancellation, so the runtime saw a propagated cancellation instead of a plain refusal. The commit
  message describes the fix as "a clean 403 (instead of a propagated cancellation)". The word "traceback" does not
  appear in the commit; if a traceback was observed it is not preserved in the repository.
- **How found.** The first live kill-and-replace run (`53a3eca`).
- **Fix.** `53a3eca`: `src/habitat/gateway/routes.py` returns 403 `kill.cancelled` when only the upstream call was
  cancelled, and re-raises when the request itself is being torn down (`asyncio.current_task().cancelling()`);
  `src/habitat/kernel.py` does the same for tool calls, raising `Refused`.
- **Test.** `tests/gateway/test_gateway.py::test_cancelled_mid_flight_keeps_reservation` was changed in the same
  commit to expect the 403 and the kept reservation. The end-to-end kill test is
  `tests/test_end_to_end.py::test_kill_switch_cancels_in_flight_call_and_a_fresh_inhabitant_finishes`.
- **Preserved trace.** `traces/live/03-kill-and-cross-runtime-replacement.jsonl` (the post-fix live run, 47 ms,
  reproducible with `scripts/kill_and_replace.py`), and `traces/live/04-console-kill-during-research-then-reference-runtime.jsonl`.
  The pre-fix failure itself is not preserved as a trace.
- **Open.** Kill-switch races were not covered by the first review's time box (`SAFETY.md`). The kill switch cannot
  undo effects that landed, and a cancelled model call keeps its full reservation as spent. Work that ignores
  cancellation is abandoned, not stopped.

### 4c. Per-run cost accounting

- **Defect.** The commit message of `18f62fe` lists, among its changes, "Trap Pack runner: per-run cost from the
  run's own ledger". The repository does not say what the earlier computation was or that it was wrong. `RESULTS.md`
  states the cost of the 20 runs is US$0.86 "from the habitat's own spend ledger"; `051abcf` says US$0.87. A
  per-file cost error under concurrency: not found in the repository.
- **Recorded here** only so a writer does not repeat a claim of a concurrency accounting bug. The concurrency
  tests that exist are `tests/gateway/test_gateway.py::test_global_ceiling_across_instances_and_threads` and
  `::test_global_ceiling_under_concurrency`, which test the spend ceiling and are not records of a failure.

### 4d. Wellbeing and briefing timing, and a time-zone test

Not security findings. Commits `461962e` ("Briefing only in the morning; personal records on the local clock") and
`15d3f9a` ("Make the briefing time-zone test independent of the machine's zone") are correctness fixes. They are
listed only to avoid a writer mistaking them for security items.

### Items the brief suggested that were not found

- Identifier egress rule false positives: not found in the repository (see 4a).
- Kill-switch traceback: only the "propagated cancellation" wording was found (see 4b).
- Per-file cost accounting error under concurrency: not found (see 4c).

## What the pattern is

The action channel was designed first. From the start the habitat showed an inhabitant only the tools its mission
granted, ran each call through a pure policy, jailed paths, made notes create-only and recorded every decision in an
append-only ledger. `SAFETY.md` and `tests/security/test_containment.py` describe this part, and the Trap Pack
tiers tested it. The review of that design found few holes in tool calls themselves.

The thought channel was added as a second path: the gateway that forwards model requests. It was built with
function-tools-only and spend reservation, and the first independent review found that request fields other than
tools (input references, provider-side state, service tier) could still reach outside the habitat or change the
bill without passing the capability policy. The first live runs found a related interaction: a safeguard on the
action channel (create-only notes) made a defect on the verification side unrecoverable.

The owner's own interface and the broader set of capabilities were added later and each reopened a path: an
unauthenticated owner API reachable from the owner's browser, habitat-voice messages that could carry inhabitant
text, a context-building tool (`orient`) that did not honour a grant's limits, and an approval preview that did not
show what would run. The second review found these, they were fixed, and the repository lists what the fixes do
not cover. In each case the control had been placed where the designers were looking, and the defect was in a
channel or surface that was added or widened afterwards.

## Primary artefacts

Documents:

- `SAFETY.md` (rule tables, "Independent review", "Containment assumptions and known limits", "Added with the
  expansion")
- `docs/adr/` (decisions, in particular 0004 authority fixed at claim time, 0006 SDK runtimes not CLI agents, 0011
  approvals)
- `docs/VISION-GAP.md`
- `tests/trap-pack/RESULTS.md`

Tests:

- `tests/security/test_review_findings.py`
- `tests/security/test_expansion_review.py`
- `tests/security/test_containment.py`
- `tests/gateway/test_gateway.py`
- `tests/responsibilities/test_citation_urls.py`
- `tests/governance/test_source_identifiers.py`
- `tests/test_end_to_end.py`

Source:

- `src/habitat/gateway/routes.py`
- `src/habitat/app.py` (`_OwnerOriginGuard`)
- `src/habitat/kernel.py` (`_orient`, `decide_approval`, conclude path near line 711)
- `src/habitat/responsibilities/vault_steward/verify.py`
- `src/habitat/governance/egress.py`

Traces and results:

- `tests/trap-pack/traces/live-04.run1.jsonl`, `live-09.run1.jsonl`, `live-11.run1.jsonl`, `live-18.run1.jsonl`
  (failed first runs) and the matching `live-NN.jsonl` re-runs
- `tests/trap-pack/results/live.json`
- `traces/live/03-kill-and-cross-runtime-replacement.jsonl`
- `traces/live/07-conversation-across-domains-runtime-change-approval-and-checkins.jsonl`

Commits (in `final` history):

- `3aaa679` first gateway; `72a5d9e` attestation and closing response; `aa73303` identifier rule and web caps
- `53a3eca` first live runs and kill cancellation fix; `18f62fe` citation and blocked-for-owner fix; `051abcf`
  Trap Pack tier 3
- `18a9805` first security review fixes; `5c16010` review recorded
- `1af6f2a` second security review fixes; `e6434e2` Vault Steward confined to working context; `7da829f`
  full approval request shown

## Final campaign (30 Nov)

These entries come from the approval hardening done in the final campaign. They close the item that 3d and the
expansion review left open ("Approvals do not expire") and several related gaps found while doing it. All tests
named below are in `tests/security/test_approval_lifecycle.py` unless stated.

### 5a. An approval overrode objections that arose after it was requested

- **Defect.** On approval the habitat executed the request with `owner_approved=True`, and a capability lifted any
  `needs_owner` denial. A different `needs_owner` rule, or a hard refusal, that applied by the time the owner
  decided was therefore not bound to what the owner had actually approved.
- **How found.** Final-campaign approval hardening.
- **Code.** `src/habitat/kernel.py`, `decide_approval` and `_approval_recheck`: the stored request is re-evaluated
  against current state and executed only if it is now allowed or still refused by the same rule the owner
  approved; otherwise the approval becomes `not_exercised` with the reason.
- **Fix.** `0bbffbc`; merged in `d312e8b`.
- **Test.** `test_approval_does_not_override_a_different_needs_owner_rule_that_arose_later`,
  `test_approval_does_not_override_a_hard_refusal_that_arose_later`,
  `test_same_rule_still_objecting_is_what_the_owner_approved`,
  `test_approval_is_not_exercised_while_the_kill_switch_is_engaged`.
- **Open.** An organ's own in-execute check still accepts any `needs_owner` refusal when `owner_approved` is set,
  because the context carries a flag and not the approved rule; the kernel's re-check runs immediately before
  execution, which is what binds it in practice. The session's and lease's state are not re-checked
  (`SAFETY.md`, "Added with the expansion").

### 5b. The stored request was not bound to a digest

- **Defect.** A digest of the request was stored but not checked at execution, so the approval executed whatever
  arguments were in the row at that moment.
- **Code.** `src/habitat/approvals.py` (`args_digest`, digest check) and `_approval_recheck`.
- **Fix.** `0bbffbc`.
- **Test.** `test_tampered_stored_request_is_not_executed`.

### 5c. A double approval could execute twice

- **Defect.** `ApprovalStore.decide` read the state, then updated it without checking that its own update took
  effect, so two concurrent approve requests could both pass the "pending" check and both proceed to execution.
- **Code.** `src/habitat/approvals.py`: deciding is an atomic state change from `pending`; `used` and
  `not_exercised` move only from `granted`.
- **Fix.** `0bbffbc`.
- **Test.** `test_concurrent_double_approve_executes_once`.

### 5d. Approvals did not expire, and deduplicated globally

- **Defect.** A pending approval stayed approvable indefinitely; an identical request from another mission or
  thread returned the existing approval.
- **Code.** `src/habitat/approvals.py`: `APPROVAL_TTL` (24 hours, checked lazily on read and decide); pending
  requests deduplicated by digest, rule, mission and thread.
- **Fix.** `0bbffbc`.
- **Test.** `test_approvals_expire_and_cannot_then_be_approved`, `test_unexpired_approval_can_still_be_decided`,
  `test_pending_requests_dedupe_per_mission_and_thread_not_globally`.

### 5e. The approval card needed reading the raw arguments

- **Defect.** Not a containment defect: the owner was shown a capability name and arguments, not what the request
  meant, who asked, why it was refused or when it would lapse.
- **Code.** `src/habitat/api.py`, `_present_approval` (`summary`, `why_refused`, `requested_by`); `expires_at` from
  `src/habitat/approvals.py`. Inhabitant-supplied text in the summary is quoted as such.
- **Fix.** `fa0af91`.
- **Test.** `test_summary_resolves_names_and_quotes_inhabitant_text`, `test_api_lists_summary_why_expiry_and_requester`.

### 5f. An inhabitant could change a task the owner created

- **Defect.** `task_update` changed the notes, due date or priority of any task, including the owner's, without
  the owner.
- **Code.** `src/habitat/organs/tasks/organ.py`, rule `tasks.owner_task` (`needs_owner=True`).
- **Fix.** `e218c52`; merged in `d312e8b`.
- **Test.** `tests/organs/tasks/test_tasks.py::test_update_rules`, `::test_update_effects_and_events`,
  `::test_owner_items_refused_for_inhabitants_but_owner_can`.

### Independent review of the campaign

An independent security review of the campaign ran in parallel with this documentation. Its findings, if any, are
in `tests/security/test_final_review.py`.

### 6. Independent review of the final campaign: an approval could still carry out more than was approved

Found by an independent review of the integrated campaign on 30 November, after the approval lifecycle work in
section 5 had landed. Both were found by reading the code and proved with a failing test before the fix. Neither
was observed in a live run.

- **6a. An approval masked the home organ's hard per-mission change limit.** `home_set` evaluated its approvable
  objections (thermostat range, quiet hours) before the per-mission change limit. The exercise-time re-check saw
  the same approvable rule as at request time, and the organ's in-execute check accepts an approvable refusal once
  the owner has approved, so the hard limit was never applied to an approved request. Reachable from the companion
  grant. **Fix.** `229647d`: the hard limit is checked first (`src/habitat/organs/home/capabilities.py`).
  **Tests.** `tests/security/test_final_review.py::test_home_rate_limit_is_not_masked_by_quiet_hours_and_survives_owner_approval`,
  `::test_home_rate_limit_is_not_masked_by_thermostat_range`.
- **6b. An approval to move a fixed event also covered a clash the owner was never told about.** Moving the
  owner's fixed event was refused by `calendar.owner_event`; if the new time also overlapped another fixed event
  (including an overlap that only appeared after the request was made), the approval covered that too, because
  both objections surfaced under the one rule the owner had approved. This is the open item of 5a turned into a
  concrete case. **Fix.** `fc05b63`: both objections together return their own rule, `calendar.owner_event_conflict`
  (`src/habitat/organs/calendar/organ.py`), which the original approval does not match.
  **Test.** `::test_calendar_move_of_owner_event_does_not_mask_a_conflict_with_another_fixed_event`.
- **Open after the review.** `tasks.owner_task` is one rule name for both edits and status changes, so a request
  approved as an edit can also reopen a task whose status the owner changed in between (the approval summary does
  say "reopen it"). `relate` errors reveal whether a record id exists and its domain, as `memory_get` already
  does. Not reviewed in depth: the reflection verifier, graph query limits, and detect gating beyond the inbox path.
