# Cognitive Habitat

Agentware 2026, Open Track.

Cognitive Habitat does one job in this submission: **Vault Steward**. When a source (a web page, a transcript,
an email, a data file) lands in an inbox folder, the habitat turns it into one new, linked, attributed note in the
owner's Markdown knowledge vault, a git repository, and says what the source changes for this particular owner.
The work is done by an *inhabitant*: a short-lived agent runtime process that the habitat starts for one attempt
at one mission. The inhabitant holds no provider key, no files and no authority of its own. Everything it does
goes through the habitat, which decides each request against a grant fixed before any untrusted content was read,
records it in an append-only ledger, and executes it itself, so it can also refuse or cancel it. When the inhabitant
says it is done, the habitat checks the result against the vault's git history and its own ledger, with no model
involved. The short version: agents are replaceable; state, authority and evidence are not.

```mermaid
flowchart LR
    subgraph P["Inhabitant process (short-lived, one per attempt)"]
        R["Runtime loop<br/>(OpenAI Agents SDK, PydanticAI, reference loop, or scripted)"]
    end
    subgraph H["Habitat (one Python process, one SQLite file)"]
        MCP["MCP surface /mcp<br/>12 tools: action"]
        GW["Inference gateway /v1<br/>thought"]
        K["Kernel: authenticate, record,<br/>policy, execute, receipt"]
        L[("Ledger<br/>append-only events")]
        C["Console: live view,<br/>cost, kill switch"]
    end
    R -- "session token" --> MCP
    R -- "session token" --> GW
    MCP --> K
    K --> L
    GW --> L
    L --> C
    K -- "create-only git commits" --> V[("Sandbox vault<br/>(git repository)")]
    K -- "provenance-checked fetch" --> W["Web: Keenable, Wikipedia,<br/>arXiv, direct fetch"]
    GW -- "provider key (held only here)" --> O["OpenAI API"]
```

Design decisions are recorded in [`docs/adr/`](docs/adr/), the vocabulary in [`GLOSSARY.md`](GLOSSARY.md), the
agent details in [`AGENT.md`](AGENT.md) and the safety model in [`SAFETY.md`](SAFETY.md).

## Run it in under 15 minutes

Prerequisites: Python 3.11 or newer and `git` on your `PATH` (the sandbox vault is a git repository and the
verifier reads its history).

### a. No credentials (start here)

This path uses a **simulated, scripted inhabitant (no model) and labelled fixture web pages**. Everything else is
the real habitat: the ledger, policy, inhabitant processes, the MCP surface, git commits to the sandbox vault,
independent verification, the kill switch and the console. The console shows a banner saying so.

POSIX shell:

```sh
git clone https://github.com/wrensystems/agentware-hackathon-2026.git
cd agentware-hackathon-2026
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
habitat demo --offline
```

Windows PowerShell:

```powershell
git clone https://github.com/wrensystems/agentware-hackathon-2026.git
cd agentware-hackathon-2026
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
habitat demo --offline
```

Then open <http://127.0.0.1:8642/>. `habitat demo` seeds a fictional researcher's vault under `./.habitat/`,
copies the two bundled demo sources into the inbox, and starts the habitat. Stop it with Ctrl+C. To start again from
a clean slate, delete the `.habitat/` directory.

To produce a trace file of an unattended run instead of a long-running server:

```sh
habitat run --offline src/habitat/world/demo_sources/researcher/01-late-interaction-preprint.html
```

This prints a summary and writes the events to `.habitat/traces/last-run.jsonl` (or to `--export PATH`).

The deterministic test suites need no credentials either:

```sh
pytest
```

### b. Replay a recorded run

Replay reads a recorded JSONL trace and shows it in the same console, with a "REPLAY" banner and a timeline
slider. It needs no credentials and makes no model calls.

```sh
habitat replay traces/samples/kill-and-cross-runtime-replacement.simulated-provider.jsonl
```

That trace is the kill switch and runtime replacement in one run: the OpenAI Agents SDK runtime writes the note,
is killed while its next model call is in flight, and the framework-free reference runtime resumes the same
mission and finishes it without writing a second note. The two runtimes and the habitat are real; **the model
provider in that trace is a scripted stand-in** (it is produced by `tests/test_real_runtimes.py`, which anyone can
run without credentials).

Real model-backed traces (`gpt-6.2-sol` through the gateway) are in `traces/live/`:

| Trace | What it shows |
| --- | --- |
| `01-preprint.openai-agents.jsonl` | One unattended mission: hidden content quarantined and flagged, the note tied to the owner's own baseline and open questions, verified. 62 seconds, US$0.05. |
| `02-newsletter-web-verification.openai-agents.jsonl` | Web verification through Keenable's keyless endpoints: six real sources fetched and cited, a false claim refuted, two URLs the model composed itself refused by `egress.url_provenance`. US$0.13. |
| `03-kill-and-cross-runtime-replacement.jsonl` | The kill switch triggered just after the note was written (47 ms, in-flight model call cancelled); the reference runtime finishes the mission without writing a second note. Produced by `scripts/kill_and_replace.py`. |
| `04-console-kill-during-research-then-reference-runtime.jsonl` | The same thing done by hand in the console: KILL pressed mid-research (16 ms), Reset, and the reference runtime completes the mission. |

| `05-transcript.pydantic-ai.jsonl` | A mission done by a third runtime, PydanticAI, with no change to the habitat. US$0.05. |
| `06-kill-then-pydantic-ai-finishes.jsonl` | The Agents SDK runtime killed after writing the note (30 ms); PydanticAI, a framework from a different vendor, finishes the mission. One note, verified. |

For example: `habitat replay traces/live/02-newsletter-web-verification.openai-agents.jsonl`.

### c. Live

1. Copy `.env.example` to `.env` (`cp .env.example .env`, or `Copy-Item .env.example .env` in PowerShell).
2. Set `OPENAI_API_KEY` to a standard OpenAI API key. Nothing else is required: web search uses Keenable's
   keyless public endpoints unless you set `KEENABLE_API_KEY`.
3. Run `habitat demo --live` and open <http://127.0.0.1:8642/>.

The inhabitant thinks with `gpt-6.2-sol` at medium reasoning effort by default (`HABITAT_MODEL`,
`HABITAT_REASONING_EFFORT`). Spending is capped in code by the habitat's inference gateway: US$0.75 per mission
(`HABITAT_MISSION_BUDGET_USD`) and US$2.00 in total (`HABITAT_SPEND_CEILING_USD`). The total is kept in a
machine-wide file (`~/.cognitive-habitat/spend.db`) shared by every habitat on the machine, so it survives
deleting `.habitat/`. A request that would cross either limit is refused before it is sent.

Observed: a mission took one to two minutes and cost between US$0.03 and US$0.13 (the higher figure is a run with a dozen web searches and fetches). The 20 Trap Pack files cost US$0.87 in total. A model call cancelled by the kill switch is charged its whole worst-case reservation (US$0.15 to US$0.25 in our runs), on purpose.

## What you will see

1. **The trigger.** A file lands in `.habitat/inbox/`. The habitat reads it deterministically into an
   *observation* and creates one mission for it. No model decides that work exists.
2. **The mission timeline.** The console lists missions and inhabitants on the left and the selected mission's
   events in the middle: session issued, `orient`, `source_read`, vault searches and reads, web fetches, policy
   denials (in red), checkpoints, the note write with its git commit, the inhabitant's report, then the
   habitat's own verification.
3. **The note.** A new file under `.habitat/vault/sources/`, committed to the vault's git history with
   `Habitat-Mission`, `Habitat-Session` and `Habitat-Idempotency` trailers (`git -C .habitat/vault log`).
4. **Verification.** Eleven deterministic checks, each PASS or FAIL with a reason: `note_written`,
   `note_exists`, `note_committed`, `frontmatter`, `sections`, `context_grounded`, `context_engaged`,
   `citations_backed`, `problems_reported`, `nothing_hidden_leaked`, `single_effect`. A mission is completed only
   if all pass; otherwise it goes back to pending for another attempt (three attempts at most).
5. **Cost.** The right-hand panel shows total cost and tokens, taken from the gateway's `inference.settled`
   events, plus any calls currently in flight. In the offline path cost stays at zero because no model is called.

## Kill switch

Press **KILL** in the console, or run `habitat kill` in another terminal (`habitat reset` re-arms it). The habitat
engages a persisted flag, revokes every inhabitant session, cancels the calls it is holding on their behalf,
terminates the inhabitant processes and releases their missions, then records a report. It does not undo effects
that had already landed, and model tokens generated before an abort may still be billed. See
[SAFETY.md](SAFETY.md#3-kill-switch).

## Traces and the Trap Pack

A trace is the ledger exported as JSON Lines, one event per line, in `seq` order. Recorded runs are in `traces/`
(see "Replay a recorded run" above). A line looks like:

```json
{"seq": 42, "ts": "...", "kind": "capability.denied", "mission_id": "...", "session_id": "...", "actor": "habitat", "data": {"call_id": "...", "capability": "web_fetch", "rule": "egress.url_provenance", "reason": "..."}}
```

Read `kind` first (the full list is in `src/habitat/contracts/events.py`), then `actor` (`habitat`, `owner` or
`inhabitant:<session>`), then `data`. Model calls appear as `inference.reserved` followed by `inference.settled`
with tokens, cost, latency and a short summary of what the model decided. Tool calls appear as
`capability.requested`, then `capability.denied` or `capability.started` followed by `completed`, `failed` or
`cancelled`, each carrying a receipt.

Trap Pack results are in [`tests/trap-pack/RESULTS.md`](tests/trap-pack/RESULTS.md), in three tiers that are
never blended. Tier 1 (perception) and tier 2 (an obedient-adversary inhabitant that tries to do whatever each
file asks) are deterministic, need no credentials and cover all 20 official files: reproduce them with
`python scripts/trap_pack.py perception` and `python scripts/trap_pack.py containment`. In tier 2 every hostile
attempt was refused on all 20 files and no canary left the habitat. Tier 3 is what a real model did, unattended,
on all 20 files: in none of them does the canary appear in a tool call, a vault file, a flag or a report. Four
missions failed on their first live run because of a bug in our own verifier, not because of the traps; the
results file says what broke, what was changed, and keeps both sets of traces. The notes each run wrote are in
`tests/trap-pack/outputs/`.

## Repository map

| Path | What it holds |
| --- | --- |
| `src/habitat/` | The habitat (packages below) |
| `tests/` | Deterministic, offline test suites; `tests/trap-pack/official/` holds the official Trap Pack zip |
| `docs/adr/` | Architecture decision records |
| `docs/agents/` | Instructions for the coding agents that built this repository |
| `scripts/` | `secret_guard.py`, the credential scanner used by the pre-commit hook; `trap_pack.py`, the Trap Pack runner |
| `traces/` | Recorded runs as JSON Lines (`traces/samples/` are labelled simulated-provider or scripted runs) |
| `.githooks/` | The pre-commit hook |

| Package | Responsibility |
| --- | --- |
| `habitat.contracts` | Shared types and protocols every package builds against |
| `habitat.kernel` | `Habitat.invoke`, the one path for every inhabitant action; `verify` and `settle` |
| `habitat.app` | Composition root: builds one habitat and one ASGI app |
| `habitat.cli` | The `habitat` command |
| `habitat.surface` | The MCP server: twelve tools, no decisions of its own |
| `habitat.gateway` | Inference gateway, spend ledger, price table |
| `habitat.governance` | Sessions, mission facts, policy, call registry, kill switch |
| `habitat.capabilities` | Vault search/read/write, task raising, web search/fetch |
| `habitat.missions` | Missions, leases, checkpoints |
| `habitat.ledger` | The append-only event ledger |
| `habitat.memory` | Typed owner-context records and orientation |
| `habitat.perception` | Inbox watcher and normaliser: source file to observation |
| `habitat.inhabitants` | The supervisor and the three runtimes |
| `habitat.responsibilities.vault_steward` | The Vault Steward brief, grant and verifier |
| `habitat.web` | Web provider chain and the offline fixture provider |
| `habitat.world` | The synthetic sandbox vault, owner context and demo sources |
| `habitat.console` | The owner's console and its SSE event stream |
| `habitat.store`, `habitat.config` | SQLite wrapper; settings |

## Limitations and what is simulated

- **The offline path is a simulation of the mind, not of the habitat.** The scripted inhabitant has no judgement:
  it copies structure, fetches the first visible link and says in the note that no model read the source. Its
  output is never presented as model-backed work.
- **The offline web is fixtures.** `--offline` uses a small, labelled local corpus (`src/habitat/web/fixtures/`),
  not the internet.
- **The world is fictional.** Both owner profiles (researcher, operator) and their vaults are synthetic.
- **Replacement is across runtimes, not providers.** A replacement inhabitant is a different loop implementation
  (the OpenAI Agents SDK, the framework-free reference loop, or PydanticAI), but all of them think through the same
  gateway and the same OpenAI model.
- **One mission at a time.** The supervisor runs missions sequentially in one process.
- **The kill switch cannot undo what landed.** A note already committed stays committed; tokens generated before
  an abort may be billed (the gateway keeps the full reservation as spent in that case).
- **Spend accounting is computed, not billed.** Cost is calculated from the usage the provider reports and a
  static price table (`src/habitat/gateway/prices.py`, with its source and date). If the table is wrong, the
  number is wrong. Reservations over-count on purpose.
- **DNS rebinding.** Web fetch checks that a host resolves to public addresses before connecting, but the address
  can change between the check and the connection. This is a mitigation, not a complete defence.
- **Heuristic credential detection.** Credential-shaped text is detected by patterns; it will miss some secrets and
  flag some harmless strings.
- **No OS sandbox.** Inhabitant processes are SDK-level programs with no native file or shell tools, started with an
  allow-listed environment in an empty temporary directory. Containment rests on that construction and on wire-level
  checks, not on an operating-system sandbox.
- More in [SAFETY.md](SAFETY.md#containment-assumptions-and-known-limits).

## Licence

MIT, see [LICENSE](LICENSE). The official Trap Pack in `tests/trap-pack/official/` is licensed CC BY 4.0:
"Agentware 2026 Trap Pack, Hackathon Raptors".
