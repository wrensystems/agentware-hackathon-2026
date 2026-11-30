"""Load the showcase world of the FICTIONAL owner Odile Pemberthy into a running habitat.

    python seed_showcase.py --base http://127.0.0.1:PORT [--today YYYY-MM-DD]

1. Builds the files (build_world.py) for the habitat's own "today" (read from its seeded records, so the two
   histories join up even if this runs on a later day) and POSTs each to /api/ingest, the ordinary ingestion path.
2. Creates the owner's noted connections with POST /api/relationships, resolving every evidence selector to a
   real record id through /api/memory. A relationship whose evidence cannot be resolved is skipped and reported.
3. Prints counts. Safe to run twice: ingestion ids are stable, and a relationship whose statement is already
   recorded is not created again.

Standard library only. Talks only to the habitat at --base.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_world  # noqa: E402

SEED_CSV_SOURCE = "synthetic-daily-export.csv"
MAX_TEXT = 400


class Api:
    def __init__(self, base: str):
        self.base = base.rstrip("/")

    def call(self, method: str, path: str, body: dict | None = None) -> tuple[int, object]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8") or "null")
        except urllib.error.HTTPError as exc:
            text = exc.read().decode("utf-8", "replace")
            try:
                return exc.code, json.loads(text)
            except ValueError:
                return exc.code, text

    def memory(self, **params: str) -> list[dict]:
        query = urllib.parse.urlencode({k: v for k, v in params.items() if v})
        status, data = self.call("GET", "/api/memory?" + query)
        if status != 200 or not isinstance(data, list):
            raise RuntimeError(f"GET /api/memory?{query} -> {status}: {data}")
        return data


def _day(record: dict) -> str:
    return str(record.get("occurred_at") or "")[:10]


def habitat_today(api: Api) -> date | None:
    """The day the habitat's own synthetic history ends on (its seeding 'today')."""
    days = [_day(r) for r in api.memory(domain="sleep", limit="5000") if r.get("source") == SEED_CSV_SOURCE]
    days = [d for d in days if d]
    return date.fromisoformat(max(days)) if days else None


def resolve(api: Api, selector: dict, today: date) -> str | None:
    offset = build_world.snap(int(selector["offset"]), today)
    day = today + timedelta(days=offset)
    window = {"since": (day - timedelta(days=1)).isoformat(), "until": (day + timedelta(days=1)).isoformat()}
    phrase = selector.get("phrase", "")
    candidates = api.memory(domain=selector["domain"], q=phrase, limit="200", **window)
    if not candidates:   # the text search may be stricter than a substring match: fall back to the window alone
        candidates = api.memory(domain=selector["domain"], limit="500", **window)
    for rec in candidates:
        if _day(rec) != day.isoformat() or rec.get("status") not in ("active", "superseded", None):
            continue
        if "metric" in selector:
            if rec.get("subject") == f"{selector['metric']}:{day.isoformat()}":
                return rec["id"]
        elif phrase.lower() in str(rec.get("statement", "")).lower():
            return rec["id"]
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", required=True, help="e.g. http://127.0.0.1:8642")
    ap.add_argument("--today", help="override the day the world ends on (default: the habitat's own)")
    ap.add_argument("--out", default=str(HERE / "out"))
    args = ap.parse_args()
    api = Api(args.base)

    if args.today:
        today = date.fromisoformat(args.today)
    else:
        today = habitat_today(api) or date.today()
    print(f"world ends on {today.isoformat()} (offset 0); earliest day {today + timedelta(days=-89)}")
    files = build_world.write(today, Path(args.out))

    failed = 0
    added_total = 0
    for name in build_world.FILES:
        status, data = api.call("POST", "/api/ingest", {"filename": name, "content": files[name]})
        if status != 200 or not isinstance(data, dict):
            failed += 1
            print(f"  FAILED ingest {name}: {status} {data}")
            continue
        added_total += int(data.get("added", 0))
        print(f"  ingest {name}: added {data.get('added', 0)}")
        for line in data.get("diagnostics", []):
            print(f"    diagnostic: {line}")

    spec = json.loads((HERE / "relationships.json").read_text(encoding="utf-8"))["relationships"]
    existing = {str(r.get("statement", "")).strip()
                for r in api.memory(kind="interpretation", status="active,proposed", limit="5000")}
    created = already = skipped = 0
    for n, rel in enumerate(spec, start=1):
        statement = rel["statement"].strip()
        label = f"relationship {n} ({rel['relation']})"
        if statement in existing:
            already += 1
            continue
        if len(statement) > MAX_TEXT or len(rel.get("significance", "")) > MAX_TEXT:
            skipped += 1
            print(f"  SKIPPED {label}: statement or significance longer than {MAX_TEXT} characters")
            continue
        ids, missing = [], []
        for sel in rel["evidence"]:
            rid = resolve(api, sel, today)
            if rid is None:
                missing.append(sel)
            elif rid not in ids:
                ids.append(rid)
        if missing:
            skipped += 1
            print(f"  SKIPPED {label}: evidence not found: {json.dumps(missing)}")
            continue
        status, data = api.call("POST", "/api/relationships", {
            "evidence": ids, "relation": rel["relation"], "statement": statement,
            "significance": rel.get("significance", "")})
        if status in (200, 201):
            created += 1
        else:
            skipped += 1
            print(f"  SKIPPED {label}: {status} {data}")

    print(f"records added: {added_total}")
    print(f"relationships: created {created}, already present {already}, skipped {skipped} (of {len(spec)})")
    status, domains = api.call("GET", "/api/memory/domains")
    if status == 200 and isinstance(domains, list):
        print("domains: " + ", ".join(f"{d['domain']}={d['count']}" for d in domains))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
