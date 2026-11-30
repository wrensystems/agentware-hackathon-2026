# Connectors

An **organ** is a territory of the owner's world (calendar, tasks, home, life, vault, web): it holds state,
capabilities and owner actions. A **connector** is how the habitat reaches an external source or service that
belongs to a territory: a folder the operator chose, an import format, a public API. The contract is
`src/habitat/contracts/connectors.py` (`Connector` Protocol, `ConnectionStatus`); the package is
`src/habitat/connectors/`, loaded as an optional extension by `habitat.app`.

## Security boundary

The owner API is local and **unauthenticated**. Therefore nothing reachable through `POST /api/connections/...`
can widen what the habitat can reach:

- Which folders may be read, which location is used for weather, and whether a web key exists are fixed by the
  operator's **environment at start**, never by an API argument.
- Connectors are **read-only towards the outside world** in this version. The local-folder connector never writes
  to the folder.
- Inhabitants get **no new tools** from connectors. Data arrives as records through the life organ's existing
  ingestion, where it is attributed (`world.changed`) and served under the usual grant limits.
- Every action appends a `habitat.note` ledger event (actor `owner`) carrying the connector name, the action and
  integer counts only: never file contents, paths of files, tokens or coordinates.

## API

- `GET /api/connections` -> list of `info()`.
- `POST /api/connections/{name}/{action}` (JSON body = args) -> `{connection: info(), result: {...}}`.
  Unknown name -> 404; unknown action or bad arguments -> 400; `{"error": "..."}`.

`info()` shape: `{name, title, territory, status, access: "read"|"read-write"|"none", summary,
detail: {label: value}, requires: [str], last_sync: iso|None, simulated: bool,
actions: [{name, label, args: [{name, label, type, required}], destructive}]}`.

Status values: `connected`, `available` (needs operator configuration, see `requires`), `experimental` (built,
not verified against the live service), `simulated`, `planned` (not built, no actions), `error`.

## Environment variables

| Variable | Used by | Meaning |
| --- | --- | --- |
| `HABITAT_KNOWLEDGE_DIRS` | local-folder | `os.pathsep`-separated **absolute** folders (`;` on Windows, `:` elsewhere). Relative entries are ignored. Read once at start. |
| `HABITAT_WEATHER_LATLON` | open-meteo | `"lat,lon"`, e.g. `"51.50,-0.12"`. Read once at start. |
| `HABITAT_WEB_PROVIDER`, `KEENABLE_API_KEY` | keenable (reported only) | Existing habitat settings; the connector reports whether a key is set, never its value. |

## Built-in connectors

### keenable (territory: web) - status only
Reports the web provider configuration: `fixture` mode -> `simulated` (offline runs answer from recorded
fixtures); otherwise `connected`, keyed or keyless public endpoints, chain keenable -> wikipedia -> arxiv with a
direct fetcher for URLs. Lists what inhabitants may do (web_search / web_fetch only when their grant allows, URL
provenance rule, no private addresses). Action `check` reports configuration only and makes no network call.

### local-folder (territory: knowledge / journals / dreams)
Without `HABITAT_KNOWLEDGE_DIRS`: `available`, no actions. With roots: `connected`, action `sync`, which walks
each root and:

- skips dot-folders and dot-files (`.obsidian`, `.git`, `.trash`, ...), does not follow symlinks, and refuses any
  file whose resolved path is outside its root;
- reads only `.md .txt .csv .json`, at most 512 KB per file and 500 files per sync (the cap is reported; sync again
  for the rest);
- strips YAML frontmatter from `.md`/`.txt` and turns its `tags` into record tags;
- passes each new or changed file to `life.ingest` under the name `folder:<root name>/<relative path>`; that name
  becomes the `source` of every record produced (provenance);
- keeps `(root, relative path, sha256, size, records, synced_at)` in its own table `connector_folder_files`, so an
  unchanged file is not re-read into ingestion. The life organ's stable record ids also prevent duplicates.

Result: `files_seen, new, changed, unchanged, skipped, records_added, capped`, plus `skipped_files` (with reasons)
and `diagnostics`. What the life organ can make of a file is what it already parses: CSV with a `date` column and
known metric columns, Markdown journal entries, JSON records. Other notes produce diagnostics, not records.

### health-import (territory: life) - an import format, not an integration
Apple Health, Health Connect, Garmin, WHOOP and MyFitnessPal are **not connected**. What exists is a documented file
format. Action `import {filename, content}` accepts everything `life.ingest` accepts plus one long format:

```csv
date,metric,value,unit,source
2026-11-27,sleep_hours,7.2,h,garmin
2026-11-27,resting_hr,58,bpm,garmin
2026-11-28,steps,9000,steps,phone
2026-11-28,bedtime,23:40,clock,phone
```

- `metric` must be one of the life organ's metrics (`sleep_hours, sleep_score, bedtime, wake_time, resting_hr,
  hrv_ms, steps, active_minutes, workout, calories, protein_g, caffeine_mg, alcohol_units, meals, mood, energy`).
- `unit` must match the metric's unit (common spellings accepted, e.g. `h`/`hours`, `bpm`, `kcal`).
- `source` is optional; it becomes a `source:<name>` tag.
- Bad rows (missing cells, unknown metric, wrong unit, non-numeric value, duplicate metric for a day) are reported
  as diagnostics and counted in `bad_rows`; the life organ additionally rejects unreadable or future dates and
  out-of-range values.

Rows are reshaped into the life organ's wide CSV (one row per date) and ingested per source. Because record ids are
derived from the file name and the date/metric, the same metric on the same day from two sources in one file is
kept once.

A future exporter-specific adapter (e.g. Apple Health `export.xml`, a Garmin CSV) would only have to translate the
exporter's file into this long CSV: map its metric names and units to the list above, convert timestamps to local
dates, aggregate intra-day samples to one daily value, and pass the result to `import`. It should stay a file
import: no account credentials pass through the habitat.

### open-meteo (territory: environment)
Keyless public forecast from `https://api.open-meteo.com/v1/forecast` (daily max/min temperature, precipitation,
sunrise, sunset, `timezone=auto`). Without `HABITAT_WEATHER_LATLON`: `available`. With it: `experimental` until a forecast has been fetched, then `connected` (it was run once against the live service on 30 November 2026 and returned a seven-day forecast), action
`sync` fetches with a 10 s timeout and stores daily values in table `connector_weather_days`, shown in `detail`.
**It has been tested only with a fake transport and has not been run against the live service.** A failed fetch
sets status `error`. Coordinates never enter the ledger.

### Planned (status `planned`, no actions)
- `home-assistant`: the real counterpart to the simulated home organ.
- `activitywatch`: the owner's digital activity from a local ActivityWatch server.
- `external-mcp`: approved external MCP servers as governed capability providers. Rule: explicit registration,
  per-tool permission, argument validation and audited execution through the habitat; never a path around
  governance.
- `google-calendar`, `google-tasks`: listed as planned only when the optional `habitat.google_connect` module is
  absent; when present, its `connectors(habitat)` objects are registered instead.

## Adding a connector
Any object with `.name`, `info()` (shape above) and `act(action, args)` (raise `KeyError` for an unknown action,
`ValueError` for bad arguments). Optional provider modules expose `connectors(habitat) -> list`; the registry
discovers `habitat.google_connect` this way.
