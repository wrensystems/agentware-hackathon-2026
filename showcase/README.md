# Public showcase

A static, explorable recording of a Cognitive Habitat: <https://cognitive-habitat.vercel.app>

The viewer enters the actual application frontend (the files frozen at tag `interface-freeze-1` under
`src/habitat/console/static/`, copied unchanged) and explores an already inhabited habitat. There is **no
backend**: no habitat process, no database, no model. Every API response is answered in the browser from a
snapshot of a real local instance.

## Rebuild

```bash
# 1. a habitat must be running locally (see the repository README); then:
"$HOME/.cognitive-habitat/venv/Scripts/python.exe" showcase/build.py --from http://127.0.0.1:8642 --out showcase/dist
"$HOME/.cognitive-habitat/venv/Scripts/python.exe" showcase/inspect_snapshot.py   # optional: summary of what was captured

# 2. deploy only the built directory
cd showcase/dist && vercel deploy --prod --yes
```

`build.py` uses the standard library only. It:

1. copies the frontend to `dist/index.html` and `dist/app/*` (the paths the app itself requests);
2. reads every GET the frontend uses (`/api/state`, threads and each thread, memory in all statuses, memory
   domains, graph, world, capabilities, responsibilities, missions, approvals, the whole ledger, connections,
   settings) and writes them to `dist/data/*.json`;
3. adds `showcase-shim.js` and `showcase.css` ahead of `app.js`;
4. runs a publish guard over `dist/` and exits non-zero if it finds a local path, a user name, a provider key
   variable, a secret-key prefix, a dotenv reference, an `api_key` field, a bearer token or token-shaped field,
   or any unexpected file type. Do not deploy a build that fails the guard.

`dist/` is not committed. `dist/.vercel/` (the CLI's project link, ids only) is kept between builds and is
never uploaded. If the Vercel CLI writes a `.env.local` into `dist/` when linking, delete it; the next build
removes it and the guard refuses unexpected files in any case.

`verify.playwright.js` is the walk used to check a deployment: both viewport sizes, all nine workspaces, a
conversation, Memory → Connections, the replay, Stop and Resume, an approval, and a count of page errors and
failed requests.

## Data provenance

- **Genuine recording.** Conversations, missions, approvals, ledger events, spend figures and the stop report
  come from a real, model-backed local run of the habitat. They are published unaltered except that local
  filesystem paths are replaced with `/habitat/...` and `state.in_flight` is emptied. `data/meta.json` records
  when and from which instance the snapshot was taken.
- **Synthetic.** The owner, Odile Pemberthy, is fictional. Her records, calendar, tasks and notes are synthetic
  sample data. The home is a labelled, stateful simulation.
- **Illustrative.** The recording's approvals were already decided when the snapshot was taken, so the shim
  adds one pending request, modelled on a recorded one and labelled "Illustrative request (not part of the
  recording)", so that the approval control can be tried. Notes a visitor keeps are tagged
  `showcase:illustrative`. Nothing else is added.

## What works, and how

| Control | In the showcase |
| --- | --- |
| Reading every workspace, filters, search, charts, inspectors | From the snapshot, filtered in the browser |
| Replay the recorded mission | Re-sends the recorded Vault Steward mission's ledger events, in order, through a stand-in event stream at compressed speed; labelled as a replay |
| Accept / reject / retract a memory record; allow / refuse an approval; switch an automation; proactivity settings; runtime choice; keep a note; new conversation | Simulated in memory for the visit, announced by a "Showcase: simulated locally" note |
| Stop everything / Resume | Simulated; the banner shows the genuine stop report recorded during the run |
| Sending a message | The message appears, and a habitat-voice note says no model is connected |
| Run an automation, upload a file, record a connection, change calendar / tasks / home, connection actions, the earlier interface, the raw ledger monitor | Showcase-only: a message explains why it is not available |

## Limitations

- Nothing a visitor does is stored or sent anywhere; reloading returns to the recording.
- No inhabitant can be summoned: there is no inference, no MCP server and no policy engine here. The policy
  decisions shown are the recorded ones, not re-evaluated.
- The frontend asks for at most 5,000 ledger events. The real habitat returns the oldest page; the shim returns
  the newest page when a recording is longer, so the recorded missions stay visible.
- Relative dates ("2 h ago") are computed against the visitor's clock, so the recording ages.
- The Content-Security-Policy allows only same-origin resources, plus inline `style` attributes, which the
  frozen frontend uses.
