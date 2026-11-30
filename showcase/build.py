"""Build the static public showcase of the Cognitive Habitat.

    python showcase/build.py --from http://127.0.0.1:8642 --out showcase/dist

What it does (standard library only):
  1. copies the frozen application frontend (src/habitat/console/static) unchanged;
  2. snapshots every GET the frontend uses from a running local habitat into dist/data/*.json,
     replacing local filesystem paths with /habitat/... (the only alteration made to recordings);
  3. injects showcase-shim.js, which answers /api/* and /events from that snapshot in the browser;
  4. scans the output for anything that must never be published and fails if it finds it.

Only the --out directory is ever deployed. Nothing here reads .env, a database or credentials.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
STATIC = REPO / "src" / "habitat" / "console" / "static"

FRONTEND = [
    "app.css", "app.js", "charts.js", "font-fraunces.woff2", "font-inter.woff2", "FONTS-LICENSE.txt",
    "view-activity.js", "view-automations.js", "view-connections.js", "view-conversation.js",
    "view-life.js", "view-memory.js", "view-settings.js", "view-today.js", "view-world.js",
]
SHIM_TAG = '<link rel="stylesheet" href="/showcase.css">\n<script src="/showcase-shim.js"></script>\n'

# ── snapshot ─────────────────────────────────────────────────────────────


def get(base: str, path: str):
    req = urllib.request.Request(base + path, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as res:  # noqa: S310 - local habitat only
        return json.loads(res.read().decode("utf-8"))


def try_get(base: str, path: str, default):
    try:
        return get(base, path)
    except Exception as exc:  # an endpoint missing from a build is not fatal
        print(f"  note: {path} unavailable ({exc}); using an empty default")
        return default


def all_events(base: str) -> list:
    out, after = [], 0
    while True:
        page = get(base, f"/api/events?after={after}&limit=2000")
        if not page:
            break
        out.extend(page)
        nxt = max(e["seq"] for e in page)
        if nxt <= after:
            break
        after = nxt
    seen, uniq = set(), []
    for e in sorted(out, key=lambda e: e["seq"]):
        if e["seq"] not in seen:
            seen.add(e["seq"])
            uniq.append(e)
    return uniq


def snapshot(base: str) -> dict:
    snap = {}
    snap["state"] = get(base, "/api/state")
    snap["threads"] = try_get(base, "/api/threads", [])
    snap["thread_details"] = {t["id"]: get(base, f"/api/threads/{t['id']}") for t in snap["threads"]}
    snap["memory"] = get(base, "/api/memory?limit=5000&status=active,proposed,superseded,retracted")
    snap["memory_domains"] = try_get(base, "/api/memory/domains", [])
    # The habitat caps one page of records; read each domain as well so nothing is left out.
    have = {r["id"] for r in snap["memory"]}
    for dom in snap["memory_domains"]:
        for status in ("active", "proposed", "superseded", "retracted"):
            for r in try_get(base, f"/api/memory?limit=5000&status={status}&domain={dom['domain']}", []):
                if r["id"] not in have:
                    have.add(r["id"])
                    snap["memory"].append(r)
    snap["graph"] = try_get(base, "/api/graph?status=active,proposed&limit=500", None) or try_get(base, "/api/graph", None)
    snap["world"] = try_get(base, "/api/world", {"organs": []})
    snap["capabilities"] = try_get(base, "/api/capabilities", [])
    snap["responsibilities"] = try_get(base, "/api/responsibilities", [])
    snap["missions"] = try_get(base, "/api/missions?limit=500", [])
    snap["approvals"] = try_get(base, "/api/approvals", [])
    snap["events"] = all_events(base)
    snap["connections"] = try_get(base, "/api/connections", [])
    snap["settings"] = try_get(base, "/api/settings", None)
    return snap


# ── sanitisation: local paths only ───────────────────────────────────────

SEP = r"(?:\\+|/+)"


def _path_rx(path: str) -> re.Pattern:
    parts = [p for p in re.split(r"[\\/]+", path) if p]
    return re.compile(SEP.join(re.escape(p) for p in parts), re.IGNORECASE)


def make_sanitiser(vault: str | None):
    rules: list[tuple[re.Pattern, str]] = []
    if vault:
        rules.append((_path_rx(vault), "/habitat/vault"))
        home = re.split(r"[\\/]+", vault.rstrip("\\/"))[:-1]
        if len(home) > 2:
            rules.append((_path_rx("/".join(home)), "/habitat"))
    # any other absolute path under a user profile, Windows or POSIX
    rules.append((re.compile(r"[A-Za-z]:" + SEP + r"Users" + SEP + r"[^\\/\s\"']+", re.IGNORECASE), "/habitat/host"))
    rules.append((re.compile(r"/(?:Users|home)/[^/\s\"']+"), "/habitat/host"))
    tail = re.compile(r"(/habitat(?:/vault|/host)?)((?:\\+[^\\\s\"'<>|]+)+)")

    def clean(s: str) -> str:
        for rx, rep in rules:
            s = rx.sub(lambda _m, rep=rep: rep, s)
        return tail.sub(lambda m: m.group(1) + re.sub(r"\\+", "/", m.group(2)), s)

    def walk(v):
        if isinstance(v, str):
            return clean(v)
        if isinstance(v, list):
            return [walk(x) for x in v]
        if isinstance(v, dict):
            return {(clean(k) if isinstance(k, str) else k): walk(x) for k, x in v.items()}
        return v

    return walk


# ── publish guard ────────────────────────────────────────────────────────

FORBIDDEN = [
    ("windows user path", re.compile(r"C:\\+Users", re.IGNORECASE)),
    ("posix user path", re.compile(r"/Users/|/home/[a-z]")),
    ("absolute windows path", re.compile(r"(?<![A-Za-z])[A-Za-z]:\\\\?[A-Za-z_.]")),
    ("local user name", re.compile(r"louis", re.IGNORECASE)),
    ("provider key variable", re.compile(r"OPENAI")),
    ("secret-key prefix", re.compile(r"(?<![A-Za-z0-9])sk-")),
    ("dotenv reference", re.compile(r"\.env(?![A-Za-z])")),
    ("api key field", re.compile(r"api_key", re.IGNORECASE)),
    ("bearer token", re.compile(r"Bearer\s+[A-Za-z0-9._~+/-]{12,}")),
    ("token-shaped field", re.compile(r"\"[a-z_]*(?:token|secret|password|authorization)\"\s*:\s*\"[^\"]{12,}\"", re.IGNORECASE)),
    ("private name", re.compile(r"wrentrading", re.IGNORECASE)),
]
TEXT_SUFFIXES = {".html", ".js", ".css", ".json", ".txt", ".md", ".svg"}


def scan(out: Path) -> list[str]:
    problems = []
    for f in sorted(out.rglob("*")):
        if not f.is_file() or ".vercel" in f.relative_to(out).parts:
            continue
        if f.suffix.lower() not in TEXT_SUFFIXES:
            if f.suffix.lower() != ".woff2":
                problems.append(f"{f.relative_to(out)}: unexpected file type")
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        for label, rx in FORBIDDEN:
            m = rx.search(text)
            if m:
                a, b = max(0, m.start() - 40), min(len(text), m.end() + 40)
                problems.append(f"{f.relative_to(out)}: {label}: ...{text[a:b]!r}...")
    return problems


# ── build ────────────────────────────────────────────────────────────────


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from", dest="base", required=True, help="base URL of a running local habitat")
    ap.add_argument("--out", default=str(HERE / "dist"))
    ap.add_argument("--instance-label", default="", help="free-text provenance note recorded in data/meta.json")
    args = ap.parse_args()
    base = args.base.rstrip("/")
    out = Path(args.out).resolve()
    if out == REPO or REPO not in out.parents or out.name != "dist":
        print("refusing: --out must be a directory named dist inside the repository")
        return 2

    print(f"snapshot from {base}")
    snap = snapshot(base)
    vault = snap["state"].get("vault") if isinstance(snap["state"], dict) else None
    snap = make_sanitiser(vault)(snap)
    if isinstance(snap["state"], dict):
        snap["state"]["vault"] = "/habitat/vault"
        snap["state"]["in_flight"] = []  # nothing is in flight in a recording

    # dist/.vercel is the Vercel CLI's local project link (ids only); it is kept across builds and never uploaded.
    out.mkdir(parents=True, exist_ok=True)
    for child in out.iterdir():
        if child.name == ".vercel":
            continue
        shutil.rmtree(child) if child.is_dir() else child.unlink()
    (out / "app").mkdir()
    (out / "data").mkdir()

    for name in FRONTEND:
        shutil.copyfile(STATIC / name, out / "app" / name)
    html = (STATIC / "app.html").read_text(encoding="utf-8")
    marker = '<script type="module" src="/app/app.js"></script>'
    if marker not in html:
        print("refusing: app.html no longer contains the expected script tag")
        return 2
    html = html.replace(marker, SHIM_TAG + marker)
    html = html.replace("<title>Cognitive Habitat</title>",
                        "<title>Cognitive Habitat</title>\n<meta name=\"robots\" content=\"noindex\">\n"
                        "<link rel=\"icon\" href=\"/favicon.svg\" type=\"image/svg+xml\">\n"
                        "<meta name=\"description\" content=\"A recorded Cognitive Habitat you can explore. "
                        "The person is fictional and the data synthetic.\">")
    (out / "index.html").write_text(html, encoding="utf-8", newline="\n")
    for name in ("showcase-shim.js", "showcase.css", "favicon.svg", "vercel.json"):
        shutil.copyfile(HERE / name, out / name)

    meta = {
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "instance": args.instance_label or "a local habitat instance",
        "counts": {k: (len(v) if isinstance(v, (list, dict)) else None) for k, v in snap.items()},
        "alterations": "Local filesystem paths replaced with /habitat/...; state.in_flight emptied. Nothing else.",
    }
    snap["meta"] = meta
    for name, value in snap.items():
        (out / "data" / f"{name}.json").write_text(
            json.dumps(value, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")

    problems = scan(out)
    if problems:
        print("PUBLISH GUARD FAILED; do not deploy:")
        for p in problems[:40]:
            print("  " + p.encode("ascii", "replace").decode("ascii"))
        return 1
    total = sum(f.stat().st_size for f in out.rglob("*") if f.is_file())
    print(f"publish guard: clean ({len(FORBIDDEN)} patterns over {sum(1 for _ in out.rglob('*'))} entries)")
    print(f"built {out} ({total / 1024:.0f} KiB): " + ", ".join(f"{k}={v}" for k, v in meta["counts"].items() if v is not None))
    return 0


if __name__ == "__main__":
    sys.exit(main())
