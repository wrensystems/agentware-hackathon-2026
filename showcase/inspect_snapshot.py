"""Print a short summary of a built snapshot (showcase/dist/data) for a human to check before deploying."""
from __future__ import annotations

import collections
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent / "dist" / "data"


def load(name: str):
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


def main() -> None:
    ev = load("events")
    kinds = collections.Counter(e["kind"] for e in ev)
    print("events:", len(ev), {k: v for k, v in kinds.items() if k.startswith(("kill", "approval", "mission.ver", "mission.comp", "mission.fail"))})
    for m in load("missions"):
        print(" mission", m["id"], m["responsibility"], m["state"], m.get("outcome"), sum(1 for e in ev if e["mission_id"] == m["id"]), "events")
    print("approvals:", [(a["id"], a.get("state"), a.get("capability")) for a in load("approvals")])
    st = load("state")
    print("kill:", st["kill"])
    print("spend:", st["spend"], "labels:", st["labels"], "vault:", st["vault"])
    details = load("thread_details")
    print("threads:", [(t["title"][:40], t["kind"], len(details[t["id"]].get("messages", []))) for t in load("threads")])
    for e in ev:
        if e["kind"] == "kill.completed":
            print("kill report:", json.dumps(e)[:700])
    print("memory:", len(load("memory")), "records")


if __name__ == "__main__":
    main()
