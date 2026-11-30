## Agent skills

### Issue tracker

Issues are tracked in GitHub Issues for `wrensystems/agentware-hackathon-2026` (via the `gh` CLI). See `docs/agents/issue-tracker.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.

## What this repository is

Cognitive Habitat: a persistent, governed environment that replaceable agent runtimes ("inhabitants") inhabit.
One Python process (`habitat serve`) owns one SQLite file and all durable state. An inhabitant is a short-lived
OS process with exactly two channels, both owned by the habitat: **action** (the habitat's MCP server) and
**thought** (the habitat's inference gateway). The habitat summons inhabitants; they are never long-lived.
The demonstration job is Vault Steward, registered as one *responsibility* — the core must not be specialised to it.

## Engineering rules (everyone, including delegated agents)

- **Contracts are law.** `src/habitat/contracts/` holds the shared types and Protocols. Read the ones for your
  package before writing anything. Do not edit `contracts/`, `store.py`, `config.py`, `pyproject.toml` or
  `CLAUDE.md` from a package branch — report what you need changed instead.
- **Stay in your package.** Touch only your package directory under `src/habitat/` and your test directory
  under `tests/`. Packages import `habitat.contracts`, `habitat.store`, `habitat.config` — never each other's internals.
- **Python:** use the shared interpreter `"$HOME/.cognitive-habitat/venv/Scripts/python.exe"` (Git Bash). Do not
  create virtualenvs or install packages. Installed: `mcp 2.3.0`, `openai-agents 0.26.0`, `openai 3.60`, `httpx2`
  (import name `httpx2`; plain `httpx` is NOT installed), `starlette`, `uvicorn`, `pydantic 2`, `trafilatura`,
  `lxml`, `pytest`, `pytest-asyncio` (asyncio_mode=auto). Otherwise standard library only.
- **Tests:** `"$HOME/.cognitive-habitat/venv/Scripts/python.exe" -m pytest tests/<your_pkg> -q`. Test first where
  practical; tests are the executable specification. Tests must be deterministic and offline: no network, no
  model calls, no sleeps longer than a fraction of a second. Use `Database()` (in-memory) and `tmp_path`.
- **No paid inference, ever, from a package branch.** No `OPENAI_API_KEY` is available to you; do not look for one.
- **No secrets in the repo.** A pre-commit guard blocks credential-shaped strings. Never read or print `.env`.
- **No fixture-specific logic.** Nothing in `src/` may match on Trap Pack canary tokens, file names or expected
  answers. Safeguards must be general. The answer files (`EXPECTED.md`, `manifest.json`) stay inside the zip.
- **Honesty in code and docs:** label simulations as simulations; do not claim guarantees the code cannot keep.
- **Cross-platform:** develops on Windows, judged on macOS/Linux. Use `pathlib`, argument lists for subprocesses
  (never `shell=True`), explicit `encoding="utf-8"`, and no POSIX-only or Windows-only calls without a fallback.
- **Commits:** small, descriptive, with **no** `Co-Authored-By` line and no AI attribution of any kind, in commits or PR bodies. Push your branch and
  open one PR against `main` with `gh pr create`. Do not merge.

## Composition contract (factory per package; the root in `habitat.app` wires these)

| Package | Public factory |
| --- | --- |
| `habitat.ledger` | `open_ledger(db) -> Ledger` |
| `habitat.missions` | `create_missions(db, ledger) -> MissionService` |
| `habitat.memory` | `create_memory(db, ledger) -> MemoryService` |
| `habitat.perception` | `normalise(raw, *, filename, declared_media_type=None) -> Observation`; `create_observation_store(db, ledger) -> ObservationStore`; `create_inbox_watcher(inbox_dir, store) -> InboxWatcher` |
| `habitat.governance` | `create_governance(db, ledger, missions, *, vault_root) -> Governance` with attributes `.sessions .facts .policy .calls .kill` |
| `habitat.gateway` | `create_spend_ledger(path, *, ceiling_usd) -> SpendLedger`; `default_prices() -> PriceTable`; `create_gateway_routes(*, settings, sessions, missions, spend, prices, calls, ledger, http_client=None) -> list[Route]` |
| `habitat.capabilities` | `build_capabilities(*, vault_root, web, facts, ledger) -> dict[str, Capability]` (the six `EFFECT_TOOLS`) |
| `habitat.web` | `create_web_provider(settings, *, http_client=None) -> WebProvider`; `FixtureProvider` |
| `habitat.console` | `create_console_routes(*, ledger, state, kill) -> list[Route]` |
| `habitat.world` | `seed_world(home, memory) -> None` |
| `habitat.responsibilities.vault_steward` | `build(vault_root) -> Responsibility` |

## Expansion (branch `expansion`): the habitat beyond one job

The qualified Agentware milestone is tagged `agentware-milestone-1`; do not break what it demonstrates. Expansion
work targets the **`expansion`** branch (open PRs with `--base expansion`), not `main`.

Vault Steward is one responsibility. The habitat is being broadened into an environment a person can talk to and
that can perceive and act across several territories of their (synthetic) life. Read before working on it:
`src/habitat/contracts/world.py` (organs), `conversation.py`, `capabilities.py` (`RuleFn`, registry),
`missions.py` (`Responsibility.on_message`, `detect`, `Mission.context`, `Grant.limits`), `memory.py` (`domain`,
`occurred_at`), and `docs/API.md` (the owner API the interface uses).

Additional rules for expansion work:

- **An organ attaches without editing the kernel, the surface or the policy engine.** It supplies state,
  capabilities (each with its own pure `rule`), owner actions and an honest `simulated` flag.
- **Simulations are labelled and stateful.** A simulated device has real, inspectable state that changes when an
  inhabitant acts. It is never described as hardware or as an external service, in code, UI or docs.
- **Everything is synthetic.** The owner is the fictional Odile Pemberthy (see
  `src/habitat/world/profiles/researcher/`). Never touch real accounts, the real Obsidian vault, or the host
  beyond the habitat's own state directory.
- **Dates in sample data are relative to "now"** (generated at seed time from an injected clock), so "last night"
  means something whenever the habitat is started.
- **Effects are attributed.** Any change to the owner's world emits `world.changed` with the actor
  (`owner`, `inhabitant:<session>`, `habitat`).

Additional factories:

| Package | Public factory |
| --- | --- |
| `habitat.organs.calendar` | `create_calendar(db, ledger) -> Organ` |
| `habitat.organs.tasks` | `create_tasks(db, ledger) -> Organ` |
| `habitat.organs.home` | `create_home(db, ledger) -> Organ` (simulated) |
| `habitat.life` | `create_life(db, ledger, memory) -> Organ` plus `ingest(filename, content) -> IngestResult`, `signals(now) -> list[dict]` |
| `habitat.conversation` | `create_conversations(db, ledger) -> ConversationStore` |
