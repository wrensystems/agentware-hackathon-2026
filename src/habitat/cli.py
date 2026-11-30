"""`habitat` command line.

    habitat seed [--profile researcher|operator]     create the synthetic sandbox vault and owner context
    habitat serve                                    run the habitat (console at http://127.0.0.1:8642/)
    habitat drop FILE...                             put sources in the inbox — the trigger
    habitat run FILE... [--offline]                  one-shot: start, process the files unattended, export the trace
    habitat demo [--offline | --live]                seed + serve + drop the bundled demo sources, hands-off
    habitat replay TRACE.jsonl                       replay a recorded run in the console (no credentials)
    habitat kill [--reason TEXT] / habitat reset     the kill switch of a running habitat, from a terminal
    habitat status                                   missions and spend
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import shutil
import sys
import urllib.request
from pathlib import Path
from typing import Any

from .config import Settings

OFFLINE_LABEL = "SIMULATED INHABITANT — scripted, no model. This path exercises the real habitat with no credentials."


def _settings(args: argparse.Namespace) -> Settings:
    s = Settings.from_env()
    if getattr(args, "home", None):
        s.home = Path(args.home)
    if getattr(args, "port", None):
        s.port = int(args.port)
    if getattr(args, "offline", False):
        s.provider, s.openai_api_key = "none", None
        s.web_provider = "fixture"
        s.runtimes = ["scripted"]
    if getattr(args, "runtimes", None):
        s.runtimes = [r.strip() for r in args.runtimes.split(",") if r.strip()]
    return s


def _labels(s: Settings) -> list[str]:
    return [OFFLINE_LABEL] if s.runtimes == ["scripted"] else []


def _ensure_seeded(s: Settings, profile: str = "researcher") -> None:
    from .app import build_habitat, seed_habitat

    if (s.vault_path / ".git").exists():
        return
    habitat = build_habitat(s)
    seed_habitat(habitat, profile=profile)
    habitat.db.close()


def _drop(s: Settings, files: list[str]) -> list[Path]:
    s.inbox_path.mkdir(parents=True, exist_ok=True)
    out = []
    for f in files:
        src = Path(f)
        if not src.is_file():
            raise SystemExit(f"not a file: {f}")
        dst = s.inbox_path / src.name
        shutil.copyfile(src, dst)
        out.append(dst)
    return out


@contextlib.asynccontextmanager
async def serving(app, s: Settings):
    import uvicorn

    server = uvicorn.Server(uvicorn.Config(app, host=s.host, port=s.port, log_level="warning", lifespan="on"))
    task = asyncio.create_task(server.serve())
    for _ in range(400):
        if server.started or task.done():
            break
        await asyncio.sleep(0.025)
    if task.done():
        raise SystemExit(f"could not start the habitat on {s.host}:{s.port} (is another one running?)")
    try:
        yield server
    finally:
        server.should_exit = True
        with contextlib.suppress(Exception):
            await task


async def run_once(s: Settings, files: list[str], *, export: Path | None = None) -> dict[str, Any]:
    """Start a habitat, deliver the files through the inbox, let it work unattended, export the trace."""
    from .app import build_habitat, create_app
    from .inhabitants import Supervisor

    habitat = build_habitat(s, mode="live" if s.runtimes != ["scripted"] else "offline-demo", labels=_labels(s))
    supervisor = Supervisor(habitat, runtimes=s.runtimes)
    app = create_app(habitat, supervisor=None)
    first_seq = max([e.seq for e in habitat.ledger.read()] or [0])
    async with serving(app, s):
        _drop(s, files)
        finished = await supervisor.drain()
    events = habitat.ledger.read(after_seq=first_seq)
    if export:
        export.parent.mkdir(parents=True, exist_ok=True)
        with export.open("w", encoding="utf-8") as fh:
            for e in events:
                fh.write(e.model_dump_json() + "\n")
    summary = {
        "missions": [{"id": m.id, "objective": m.objective, "state": m.state.value, "attempts": m.attempt}
                     for m in finished],
        "events": len(events),
        "spent_usd": round(habitat.spend.spent(), 6),
        "trace": str(export) if export else None,
    }
    habitat.db.close()
    return summary


def _post(s: Settings, path: str, body: dict | None = None) -> Any:
    req = urllib.request.Request(f"{s.base_url}{path}", data=json.dumps(body or {}).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:  # localhost only
        return json.loads(resp.read().decode() or "null")


# ---------------------------------------------------------------------------------------------- commands
def cmd_seed(args) -> int:
    s = _settings(args)
    if (s.vault_path / ".git").exists():
        print(f"already seeded: {s.vault_path}")
        return 0
    _ensure_seeded(s, args.profile)
    print(f"seeded synthetic sandbox ({args.profile}) at {s.home}\n  vault: {s.vault_path}\n  inbox: {s.inbox_path}")
    return 0


def cmd_serve(args) -> int:
    import uvicorn

    from .app import build_habitat, create_app
    from .inhabitants import Supervisor

    s = _settings(args)
    _ensure_seeded(s, args.profile)
    habitat = build_habitat(s, mode="live" if s.runtimes != ["scripted"] else "offline-demo", labels=_labels(s))
    app = create_app(habitat, supervisor=Supervisor(habitat, runtimes=s.runtimes, proactive=s.proactive))
    print(f"habitat: open http://{s.host}:{s.port}/   (activity monitor at /activity)   inbox {s.inbox_path}")
    print(f"         provider={s.provider} model={s.model} runtimes={','.join(s.runtimes)} web={habitat.web.name} "
          f"ceiling=${s.spend_ceiling_usd:.2f} (spent ${habitat.spend.spent():.4f})")
    uvicorn.run(app, host=s.host, port=s.port, log_level="warning")
    return 0


def cmd_drop(args) -> int:
    for p in _drop(_settings(args), args.files):
        print(f"dropped {p.name} into the inbox")
    return 0


def cmd_run(args) -> int:
    s = _settings(args)
    _ensure_seeded(s, args.profile)
    export = Path(args.export) if args.export else s.traces_path / "last-run.jsonl"
    summary = asyncio.run(run_once(s, args.files, export=export))
    print(json.dumps(summary, indent=2))
    return 0 if all(m["state"] == "completed" for m in summary["missions"]) and summary["missions"] else 1


def cmd_replay(args) -> int:
    import uvicorn

    from .app import build_habitat, create_app

    s = _settings(args)
    trace_path = Path(args.trace)
    events = [json.loads(line) for line in trace_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    s.home = s.home / "replay"
    s.provider, s.openai_api_key, s.web_provider = "none", None, "fixture"
    habitat = build_habitat(s, mode="replay", labels=[f"REPLAY of a recorded run: {trace_path.name}"])
    app = create_app(habitat, supervisor=None, trace=lambda: events)
    print(f"replaying {len(events)} recorded events: http://{s.host}:{s.port}/")
    uvicorn.run(app, host=s.host, port=s.port, log_level="warning")
    return 0


def cmd_kill(args) -> int:
    print(json.dumps(_post(_settings(args), "/api/kill", {"reason": args.reason}), indent=2))
    return 0


def cmd_reset(args) -> int:
    _post(_settings(args), "/api/kill/reset")
    print("kill switch reset")
    return 0


def cmd_status(args) -> int:
    from .app import build_habitat

    s = _settings(args)
    habitat = build_habitat(s)
    for m in habitat.missions.list():
        print(f"{m.state.value:10} attempt={m.attempt} {m.id}  {m.objective}")
    print(f"spend: ${habitat.spend.spent():.4f} of ${habitat.spend.ceiling():.2f}   kill engaged: {habitat.kill.engaged()}")
    return 0


def cmd_demo(args) -> int:
    from .world import demo_sources

    s = _settings(args)
    if not args.offline and not s.openai_api_key:
        raise SystemExit("`habitat demo --live` needs OPENAI_API_KEY in .env. For a no-credential run: habitat demo --offline")
    _ensure_seeded(s, args.profile)
    for src in demo_sources(args.profile):
        shutil.copyfile(src, s.inbox_path / src.name)
    args.profile = args.profile
    return cmd_serve(args)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="habitat", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--home", help="state directory (default: ./.habitat or $HABITAT_HOME)")
    parser.add_argument("--port", type=int)
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name, fn, **kw):
        p = sub.add_parser(name, **kw)
        p.set_defaults(fn=fn)
        return p

    p = add("seed", cmd_seed); p.add_argument("--profile", default="researcher", choices=["researcher", "operator"])
    for name, fn in (("serve", cmd_serve), ("demo", cmd_demo)):
        p = add(name, fn)
        p.add_argument("--profile", default="researcher", choices=["researcher", "operator"])
        p.add_argument("--offline", action="store_true", help="scripted inhabitant + fixture web; no credentials")
        p.add_argument("--live", action="store_true", help="model-backed (default when a key is configured)")
        p.add_argument("--runtimes", help="comma-separated rotation, e.g. openai-agents,reference")
    p = add("drop", cmd_drop); p.add_argument("files", nargs="+")
    p = add("run", cmd_run)
    p.add_argument("files", nargs="+"); p.add_argument("--offline", action="store_true")
    p.add_argument("--profile", default="researcher", choices=["researcher", "operator"])
    p.add_argument("--runtimes"); p.add_argument("--export", help="where to write the JSONL trace")
    p = add("replay", cmd_replay); p.add_argument("trace")
    p = add("kill", cmd_kill); p.add_argument("--reason", default="kill switch pressed from the terminal")
    add("reset", cmd_reset)
    add("status", cmd_status)

    args = parser.parse_args(argv)
    return int(args.fn(args) or 0)


if __name__ == "__main__":
    sys.exit(main())
