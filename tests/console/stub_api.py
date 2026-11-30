"""DEVELOPMENT STUB of the owner API (docs/API.md) for building the habitat interface without the real backend.

Everything here is canned, in-memory and simulated: there is no inhabitant, no model and no spend. A posted
message is answered by a scripted fake turn that emits plausible ledger events and alternates the `runtime`
label between `openai-agents` and `pydantic-ai`. Never wire this into `habitat serve`.

Run:  python tests/console/stub_api.py --port 8690
"""
from __future__ import annotations

import argparse
import asyncio
import itertools
import json
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from habitat.console import create_console_routes  # noqa: E402
from habitat.contracts.events import Event, K  # noqa: E402

NOW = datetime.now(timezone.utc).replace(microsecond=0)
SCENES = {"evening": [("study_lamp", "on", True), ("bedroom_lamp", "on", True), ("bedroom_lamp", "brightness", 30)],
          "night": [("study_lamp", "on", False), ("bedroom_lamp", "on", False), ("living_thermostat", "target_c", 17.5)],
          "away": [("study_lamp", "on", False), ("bedroom_lamp", "on", False), ("front_door_lock", "locked", True)],
          "morning": [("study_blind", "position", 100), ("living_thermostat", "target_c", 20.0)]}
_PRIORITY = {"high": 1, "normal": 2, "low": 3}
_ids = itertools.count(1)


def nid(prefix: str) -> str:
    return f"{prefix}_{next(_ids):06d}{random.randrange(16**4):04x}"


def iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


# ---------------------------------------------------------------------------------------------- ledger
class _Sub:
    def __init__(self, ledger: "StubLedger", backlog: list[Event]):
        self.q: asyncio.Queue[Event] = asyncio.Queue()
        for e in backlog:
            self.q.put_nowait(e)
        self.ledger = ledger

    def __aiter__(self):
        return self

    async def __anext__(self) -> Event:
        return await self.q.get()

    def close(self) -> None:
        if self in self.ledger.subs:
            self.ledger.subs.remove(self)


class StubLedger:
    def __init__(self) -> None:
        self.events: list[Event] = []
        self.subs: list[_Sub] = []

    def append(self, kind, *, mission_id=None, session_id=None, actor="habitat", data=None) -> Event:
        e = Event(seq=len(self.events) + 1, ts=now(), kind=kind, mission_id=mission_id, session_id=session_id,
                  actor=actor, data=data or {})
        self.events.append(e)
        for s in list(self.subs):
            s.q.put_nowait(e)
        return e

    def read(self, *, after_seq=0, mission_id=None, session_id=None, kinds=None, limit=None):
        out = [e for e in self.events if e.seq > (after_seq or 0)]
        if mission_id:
            out = [e for e in out if e.mission_id == mission_id]
        if kinds:
            out = [e for e in out if e.kind in kinds]
        return out[:limit] if limit else out

    def subscribe(self, *, after_seq=None):
        sub = _Sub(self, [e for e in self.events if e.seq > (after_seq or 0)] if after_seq is not None else [])
        self.subs.append(sub)
        return sub

    def export_jsonl(self, path, *, mission_id=None):  # pragma: no cover - not used by the stub
        return 0


# ---------------------------------------------------------------------------------------------- state
class Stub:
    def __init__(self) -> None:
        self.ledger = StubLedger()
        self.kill_engaged = False
        self.runtime_choice = "rotate"
        self.rotation = itertools.cycle(["openai-agents", "pydantic-ai"])
        self.spent = 2.48
        self.this_habitat = 0.31
        self.threads: dict[str, dict] = {}
        self.messages: dict[str, list[dict]] = {}
        self.memory: dict[str, dict] = {}
        self.missions: dict[str, dict] = {}
        self.approvals: dict[str, dict] = {}
        self.responsibilities: dict[str, dict] = {}
        self.calendar: list[dict] = []
        self.tasks: list[dict] = []
        self.rooms: list[dict] = []
        self.readings: dict[str, Any] = {}
        self.vault_recent: list[dict] = []
        self.seed()

    # ---- seed ---------------------------------------------------------------------------------
    def seed(self) -> None:
        L = self.ledger
        L.append(K.NOTE, data={"message": "DEVELOPMENT STUB started: canned data, simulated turns, no model calls"})
        conv = self.open_thread("Since Monday", "conversation", NOW - timedelta(days=2))
        self.open_thread("Notices", "notices", NOW - timedelta(days=6))
        self.notices_id = next(t["id"] for t in self.threads.values() if t["kind"] == "notices")
        self.conv_id = conv["id"]
        m = self.add_message(conv["id"], "owner", "I slept badly again. Is there anything on tomorrow I could move?",
                             ts=NOW - timedelta(hours=20))
        self.add_message(conv["id"], "inhabitant",
                         "Two nights under six hours. Tomorrow's 'Reading group prep' at 08:30 is flexible; the "
                         "10:00 supervision is fixed. I can push the prep to the afternoon if you want.",
                         mission_id=m["mission_id"], session_id="ses_7f3a91c2", runtime="openai-agents",
                         ts=NOW - timedelta(hours=20) + timedelta(seconds=14))
        m2 = self.add_message(conv["id"], "owner", "Yes, move it to 14:00.", ts=NOW - timedelta(hours=19, minutes=58))
        self.add_message(conv["id"], "inhabitant",
                         "Moved 'Reading group prep' to 14:00. Nothing else changed.",
                         mission_id=m2["mission_id"], session_id="ses_c40d2e88", runtime="pydantic-ai",
                         ts=NOW - timedelta(hours=19, minutes=57))
        self.add_message(self.notices_id, "inhabitant",
                         "Your HRV has been below its two-week average for three mornings. I have not changed "
                         "anything; it is noted under Understanding as a proposed interpretation.",
                         mission_id=None, session_id="ses_19bb0a47", runtime="openai-agents",
                         ts=NOW - timedelta(hours=7))

        # memory --------------------------------------------------------------------------------
        day = NOW.replace(hour=6, minute=30, second=0)
        for i in range(14, 0, -1):
            hours = round(7.2 - (0.9 if i < 4 else 0) + random.uniform(-0.7, 0.6), 1)
            self.add_record("observation", "sleep", "sleep:duration", f"Slept {hours} h.", "sleep-export.csv",
                            occurred_at=day - timedelta(days=i), confidence=0.95,
                            tags=[f"value:{hours}", "unit:h"])
            hrv = int(52 - (9 if i < 4 else 0) + random.uniform(-5, 5))
            self.add_record("observation", "physiology", "physiology:hrv", f"Morning HRV {hrv} ms.",
                            "watch-export.json", occurred_at=day - timedelta(days=i) + timedelta(minutes=20),
                            confidence=0.9, tags=[f"value:{hrv}", "unit:ms"])
            steps = random.randint(4200, 11800)
            self.add_record("observation", "activity", "activity:steps", f"{steps} steps.", "watch-export.json",
                            occurred_at=day - timedelta(days=i) + timedelta(hours=15), confidence=0.9,
                            tags=[f"value:{steps}", "unit:steps"])
        self.add_record("self_report", "sleep", "sleep:feeling", "I feel worse after nights with late screen time.",
                        "owner", occurred_at=NOW - timedelta(days=9))
        self.add_record("self_report", "journal", "journal:2-days-ago",
                        "Long day. The retrieval chapter still feels unfinished, and I keep rewriting the same "
                        "paragraph instead of running the evaluation.", "journal-entries.md",
                        occurred_at=NOW - timedelta(days=2))
        self.add_record("self_report", "dream", "dream:library",
                        "Dreamt of a library where every book had my handwriting but none of my words.",
                        "journal-entries.md", occurred_at=NOW - timedelta(days=4))
        self.add_record("self_report", "aspiration", "aspiration:thesis",
                        "Submit the thesis draft before the spring break.", "owner",
                        occurred_at=NOW - timedelta(days=30))
        self.add_record("self_report", "priority", "priority:this-week",
                        "This week: the evaluation chapter comes before reviewing.", "owner",
                        occurred_at=NOW - timedelta(days=3))
        self.add_record("self_report", "relationship", "relationship:marguerite",
                        "Marguerite (sister) - call on Sundays; she is moving flat this month.", "owner",
                        occurred_at=NOW - timedelta(days=12))
        self.add_record("self_report", "preference", "preference:mornings",
                        "No meetings before 09:30 unless I booked them myself.", "owner",
                        occurred_at=NOW - timedelta(days=40))
        self.add_record("self_report", "preference", "preference:sample-size",
                        "Whenever a result is reported, state the sample size and the uncertainty.", "owner",
                        occurred_at=NOW - timedelta(days=60))
        self.add_record("self_report", "history", "history:phd-start",
                        "Started the PhD in information retrieval three years ago, after four years in industry.",
                        "owner", occurred_at=NOW - timedelta(days=900))
        old = self.add_record("self_report", "belief", "belief:small-sample-results",
                              "Small-sample results are worthless.", "owner",
                              occurred_at=NOW - timedelta(days=200))
        new = self.add_record("self_report", "belief", "belief:small-sample-results",
                              "Small-sample results are useful as leads, never as conclusions.", "owner",
                              occurred_at=NOW - timedelta(days=20))
        old.update(status="superseded", superseded_by=new["id"], valid_to=iso(NOW - timedelta(days=20)))
        self.add_record("interpretation", "sleep", "pattern:late-screens",
                        "Nights after evening laptop work are on average 50 minutes shorter.", "inhabitant:ses_19bb0a47",
                        occurred_at=NOW - timedelta(days=1), confidence=0.6, status="proposed",
                        evidence_refs=["sleep-export.csv", "calendar"])
        self.add_record("interpretation", "physiology", "pattern:hrv-dip",
                        "HRV has been below its two-week average for three mornings; possibly accumulated sleep debt.",
                        "inhabitant:ses_19bb0a47", occurred_at=NOW - timedelta(hours=7), confidence=0.45,
                        status="proposed", evidence_refs=["watch-export.json"])
        self.add_record("interpretation", "work", "pattern:rewriting",
                        "Rewriting loops tend to appear when an evaluation run is overdue.", "inhabitant:ses_7f3a91c2",
                        occurred_at=NOW - timedelta(days=6), confidence=0.55)
        self.add_record("outcome", "work", "outcome:calendar-move",
                        "'Reading group prep' moved to 14:00; calendar receipt checked.", "mission:" + m2["mission_id"],
                        occurred_at=NOW - timedelta(hours=19, minutes=57), confidence=1.0,
                        evidence_refs=["rcp_calendar_move"])
        self.add_record("source", "work", "source:bm25-survey",
                        "A 2025 survey claims BM25 remains competitive on small personal collections (n=3 corpora).",
                        "https-example-survey (fixture)", occurred_at=NOW - timedelta(days=15), confidence=None)

        # world --------------------------------------------------------------------------------
        def at(days, h, m=0):
            return (NOW + timedelta(days=days)).replace(hour=h, minute=m, second=0)

        for d, h, mm, dur, title, loc, flex, by in [
            (0, 9, 30, 60, "Supervision with Prof. Achterberg", "Room 3.14", False, "owner"),
            (0, 14, 0, 90, "Reading group prep", "Study", True, "inhabitant:ses_c40d2e88"),
            (0, 18, 30, 60, "Swim", "Municipal pool", True, "owner"),
            (1, 10, 0, 60, "Lab meeting", "Seminar room", False, "owner"),
            (1, 16, 0, 30, "Call Marguerite about the move", "", True, "owner"),
            (2, 8, 30, 120, "Evaluation run block", "Study", True, "owner"),
            (3, 12, 30, 60, "Lunch with Ines", "Cafe Lumen", False, "owner"),
            (4, 9, 0, 240, "Writing: chapter 4", "Study", True, "owner"),
            (5, 11, 0, 60, "Reading group", "Library annex", False, "owner"),
        ]:
            s = at(d, h, mm)
            self.calendar.append({"id": nid("evt"), "title": title, "start": iso(s), "end": iso(s + timedelta(minutes=dur)),
                                  "location": loc, "notes": "", "flexible": flex, "created_by": by,
                                  "status": "confirmed"})
        for title, due, status, prio, by in [
            ("Run the BM25 baseline on the diary corpus", at(-1, 17), "open", "high", "owner"),
            ("Reply to the workshop PC about reviewing", at(1, 12), "open", "normal", "owner"),
            ("Confirm the venue for the reading group", at(4, 12), "open", "normal", "inhabitant:ses_7f3a91c2"),
            ("Renew library card", at(9, 12), "open", "low", "owner"),
            ("Send Marguerite the van rental link", at(-2, 12), "done", "normal", "owner"),
        ]:
            self.tasks.append({"id": nid("tsk"), "title": title, "notes": "", "due": due.date().isoformat(), "status": status,
                               "priority": _PRIORITY[prio], "created_by": by, "created_at": iso(NOW - timedelta(days=3)),
                               "updated_at": iso(NOW - timedelta(days=1))})
        self.rooms = [
            {"name": "Study", "devices": [
                {"id": "study_lamp", "kind": "light", "name": "Desk lamp", "state": {"on": False, "brightness": 70},
                 "controllable_by_inhabitants": True},
                {"id": "study_blind", "kind": "blind", "name": "Window blind", "state": {"position": 40},
                 "controllable_by_inhabitants": True}]},
            {"name": "Living room", "devices": [
                {"id": "living_thermostat", "kind": "thermostat", "name": "Thermostat",
                 "state": {"target_c": 19.5, "current_c": 19.1, "mode": "heat"}, "controllable_by_inhabitants": True},
                {"id": "living_speaker", "kind": "speaker", "name": "Speaker", "state": {"playing": False, "volume": 25},
                 "controllable_by_inhabitants": False}]},
            {"name": "Bedroom", "devices": [
                {"id": "bedroom_lamp", "kind": "light", "name": "Bedside lamp", "state": {"on": True, "brightness": 30},
                 "controllable_by_inhabitants": True},
                {"id": "bedroom_sensor", "kind": "sensor", "name": "Air sensor", "state": {"co2_ppm": 820, "humidity": 48},
                 "controllable_by_inhabitants": False}]},
            {"name": "Hall", "devices": [
                {"id": "front_door_lock", "kind": "lock", "name": "Front door", "state": {"locked": True},
                 "controllable_by_inhabitants": False}]},
        ]
        self.readings = {"outdoor_c": 7.5, "indoor_c": 19.1}
        for i, (p, t, by) in enumerate([
            ("sources/2026-bm25-personal-collections.md", "BM25 on personal collections (survey)", "inhabitant:ses_7f3a91c2"),
            ("journal/reading-notes-week-47.md", "Reading notes, week 47", "owner"),
            ("sources/annotator-agreement-blogpost.md", "Annotator agreement, a blog post", "inhabitant:ses_c40d2e88"),
        ]):
            self.vault_recent.append({"path": p, "title": t, "committed_at": iso(NOW - timedelta(hours=5 + 9 * i)), "by": by})

        # responsibilities, missions, approvals ---------------------------------------------------
        base_budget = {"max_turns": 40, "max_seconds": 600, "max_cost_usd": 0.75, "max_attempts": 3}
        self.responsibilities = {
            "companion": {"name": "companion", "description": "Answer the owner in conversation, using what the habitat knows and the tools of its world.",
                          "triggers": ["conversation"], "interactive": True, "enabled": True,
                          "grant": {"capabilities": ["say", "conversation_history", "orient", "memory_search", "calendar_view", "calendar_move", "task_add", "home_view", "home_set", "remember"],
                                    "vault_write_prefixes": [], "allow_overwrite": False, "web_search": False, "web_fetch": False,
                                    "budget": base_budget, "limits": {"home": {"devices": ["study_lamp", "bedroom_lamp", "living_thermostat", "study_blind"], "thermostat_range_c": [17, 22]},
                                                                      "calendar": {"move_only_flexible": True}}}},
            "vault-steward": {"name": "vault-steward", "description": "File each source dropped in the inbox as one note in the vault, keeping claims, checks and interpretations apart.",
                              "triggers": ["inbox"], "interactive": False, "enabled": True,
                              "grant": {"capabilities": ["orient", "source_read", "vault_search", "vault_read", "vault_write_note", "web_search", "web_fetch", "task_raise", "flag", "remember", "checkpoint", "report"],
                                        "vault_write_prefixes": ["sources/"], "allow_overwrite": False, "web_search": True, "web_fetch": True,
                                        "budget": base_budget, "limits": {}}},
            "morning-brief": {"name": "morning-brief", "description": "Each morning, notice what changed overnight (sleep, calendar, overdue tasks) and say it once.",
                              "triggers": ["detect"], "interactive": False, "enabled": True,
                              "grant": {"capabilities": ["orient", "memory_search", "calendar_view", "task_list", "say", "remember"],
                                        "vault_write_prefixes": [], "allow_overwrite": False, "web_search": False, "web_fetch": False,
                                        "budget": {**base_budget, "max_cost_usd": 0.2}, "limits": {}}},
        }
        for resp, obj, state, ago in [
            ("vault-steward", "File bm25-personal-collections.html into the vault", "completed", 5),
            ("morning-brief", "Brief the owner on overnight changes", "completed", 7),
            ("vault-steward", "File annotator-agreement.html into the vault", "completed", 14),
            ("vault-steward", "File scanned-flyer.pdf into the vault", "blocked", 26),
            ("companion", "Respond to the owner in 'Since Monday'", "completed", 20),
        ]:
            mid = nid("mis")
            self.missions[mid] = {"id": mid, "responsibility": resp, "objective": obj, "state": state,
                                  "observation_id": None, "grant": self.responsibilities[resp]["grant"], "attempt": 1,
                                  "lease_session": None, "lease_expires": None, "dedupe_key": None, "context": {},
                                  "created_at": iso(NOW - timedelta(hours=ago)), "updated_at": iso(NOW - timedelta(hours=ago)),
                                  "outcome": "done" if state == "completed" else "blocked", "summary": None}
        for r in self.responsibilities.values():
            r["last_fired"] = max((m["created_at"] for m in self.missions.values() if m["responsibility"] == r["name"]), default=None)
        apr_mission = nid("mis")
        self.missions[apr_mission] = {"id": apr_mission, "responsibility": "companion", "objective": "Respond to the owner in 'Since Monday'",
                                      "state": "blocked", "observation_id": None, "grant": self.responsibilities["companion"]["grant"],
                                      "attempt": 1, "lease_session": None, "lease_expires": None, "dedupe_key": None,
                                      "context": {"thread_id": self.conv_id}, "created_at": iso(NOW - timedelta(minutes=40)),
                                      "updated_at": iso(NOW - timedelta(minutes=39)), "outcome": "blocked", "summary": None}
        aid = nid("apr")
        self.approvals[aid] = {"id": aid, "mission_id": apr_mission, "thread_id": self.conv_id, "capability": "home_set",
                               "args_preview": '{"device": "living_speaker", "state": {"playing": true, "volume": 20}}',
                               "rule": "home.device-not-granted", "reason": "living_speaker is not among the devices this grant may control",
                               "state": "pending", "requested_at": iso(NOW - timedelta(minutes=39)), "decided_at": None,
                               "session_id": "ses_c40d2e88", "args": {"device": "living_speaker", "state": {"playing": True, "volume": 20}},
                               "outcome": None}
        L.append(K.APPROVAL_REQUESTED, mission_id=apr_mission, session_id="ses_c40d2e88", actor="inhabitant:ses_c40d2e88",
                 data={"approval_id": aid, "capability": "home_set", "rule": "home.device-not-granted",
                       "reason": self.approvals[aid]["reason"], "args_preview": self.approvals[aid]["args_preview"]})

    # ---- replay a recorded ledger (e.g. traces/live/*.jsonl) as habitat state ----------------------
    def load_trace(self, path: str | Path) -> int:
        """Append a recorded trace's events (keeping their timestamps) and rebuild the conversation threads,
        messages, missions and approvals those events describe, so the interface renders real event shapes."""
        n = 0
        for raw in Path(path).read_text(encoding="utf-8").splitlines():
            if not raw.strip():
                continue
            e = Event.model_validate_json(raw)
            d = e.data
            e = e.model_copy(update={"seq": len(self.ledger.events) + 1})
            self.ledger.events.append(e)
            n += 1
            if e.kind in (K.OWNER_SAID, K.INHABITANT_SAID):
                tid = d.get("thread_id")
                if tid not in self.threads:
                    kind = d.get("thread_kind") or "conversation"
                    if kind == "notices":
                        tid = self.notices_id
                    else:
                        self.threads[tid] = {"id": tid, "title": "Recorded conversation", "kind": "conversation",
                                             "created_at": iso(e.ts), "updated_at": iso(e.ts)}
                        self.messages[tid] = []
                role = d.get("role") or ("owner" if e.kind == K.OWNER_SAID else "inhabitant")
                self.messages[tid].append({"id": d.get("message_id") or nid("msg"), "thread_id": tid, "role": role,
                                           "text": d.get("text", ""), "mission_id": e.mission_id, "session_id": e.session_id,
                                           "runtime": d.get("runtime"), "ts": iso(e.ts)})
                self.threads[tid]["updated_at"] = iso(e.ts)
            elif e.kind == K.MISSION_CREATED and e.mission_id:
                resp = d.get("responsibility") or "companion"
                self.missions[e.mission_id] = {"id": e.mission_id, "responsibility": resp, "objective": d.get("objective", ""),
                                               "state": "pending", "observation_id": None, "grant": d.get("grant") or {"capabilities": []},
                                               "attempt": 0, "lease_session": None, "lease_expires": None, "dedupe_key": None,
                                               "context": d.get("context") or {}, "created_at": iso(e.ts), "updated_at": iso(e.ts),
                                               "outcome": None, "summary": None}
            elif e.kind.startswith("mission.") and e.mission_id in self.missions:
                state = e.kind.split(".", 1)[1]
                if state in ("claimed", "completed", "failed", "blocked"):
                    self.missions[e.mission_id]["state"] = state
            elif e.kind == K.APPROVAL_REQUESTED:
                self.approvals[d["approval_id"]] = {"id": d["approval_id"], "mission_id": e.mission_id, "session_id": e.session_id,
                                                    "thread_id": d.get("thread_id"), "capability": d.get("capability"),
                                                    "args": d.get("args_preview"), "args_preview": d.get("args_preview"),
                                                    "rule": d.get("rule"), "reason": d.get("reason"), "state": "pending",
                                                    "requested_at": iso(e.ts), "decided_at": None, "outcome": None}
            elif e.kind in (K.APPROVAL_GRANTED, K.APPROVAL_DENIED, K.APPROVAL_USED) and d.get("approval_id") in self.approvals:
                a = self.approvals[d["approval_id"]]
                a["state"] = {K.APPROVAL_GRANTED: "granted", K.APPROVAL_DENIED: "denied", K.APPROVAL_USED: "used"}[e.kind]
                a["decided_at"] = a["decided_at"] or iso(e.ts)
                a["outcome"] = d.get("outcome") or a["outcome"]
        return n

    # ---- helpers --------------------------------------------------------------------------------
    def open_thread(self, title, kind="conversation", at=None):
        t = {"id": nid("thr"), "title": title, "kind": kind, "created_at": iso(at or now()), "updated_at": iso(at or now())}
        self.threads[t["id"]] = t
        self.messages[t["id"]] = []
        return t

    def add_message(self, thread_id, role, text, *, mission_id=None, session_id=None, runtime=None, ts=None, emit=True):
        if role == "owner" and mission_id is None:
            mission_id = nid("mis")
        msg = {"id": nid("msg"), "thread_id": thread_id, "role": role, "text": text, "mission_id": mission_id,
               "session_id": session_id, "runtime": runtime, "ts": iso(ts or now())}
        self.messages[thread_id].append(msg)
        self.threads[thread_id]["updated_at"] = msg["ts"]
        if emit:
            if role == "owner":
                self.ledger.append(K.OWNER_SAID, mission_id=mission_id, actor="owner",
                                   data={"thread_id": thread_id, "message_id": msg["id"], "text": text})
            else:   # like the real store, habitat-role messages are also emitted as conversation.inhabitant_said
                self.ledger.append(K.INHABITANT_SAID, mission_id=mission_id, session_id=session_id,
                                   actor=f"inhabitant:{session_id}" if role == "inhabitant" else "habitat",
                                   data={"thread_id": thread_id, "message_id": msg["id"], "text": text, "runtime": runtime,
                                         "role": role, "thread_kind": self.threads[thread_id]["kind"]})
        return msg

    def add_record(self, kind, domain, subject, statement, source, *, occurred_at=None, confidence=None,
                   status="active", tags=None, evidence_refs=None):
        r = {"id": nid("mem"), "kind": kind, "domain": domain, "occurred_at": iso(occurred_at), "subject": subject,
             "statement": statement, "source": source, "evidence_refs": evidence_refs or [], "confidence": confidence,
             "status": status, "tags": tags or [], "valid_from": iso(occurred_at or now()), "valid_to": None,
             "superseded_by": None, "created_at": iso(occurred_at or now())}
        self.memory[r["id"]] = r
        return r

    def state(self) -> dict:
        return {
            "mode": "offline-demo",
            "labels": ["DEVELOPMENT STUB: canned data, no real inhabitant", "SYNTHETIC OWNER", "SIMULATED HOME"],
            "owner": {"name": "Odile Pemberthy", "profile": "researcher", "synthetic": True},
            "provider": "none", "model": "stub",
            "runtimes": ["openai-agents", "reference", "pydantic-ai"],
            "conversation_runtime": self.runtime_choice,
            "spend": {"spent_usd": round(self.spent, 4), "ceiling_usd": 27.0, "this_habitat_usd": round(self.this_habitat, 4)},
            "kill": {"engaged": self.kill_engaged},
            "in_flight": [], "web": "fixture", "vault": "~/.cognitive-habitat/vault", "prices_source": "stub",
        }

    def world(self) -> dict:
        # owner action names and argument shapes mirror the real organs (src/habitat/organs/*, src/habitat/life)
        obj = lambda props, req: {"type": "object", "properties": props, "required": req, "additionalProperties": False}
        s, b = {"type": "string"}, {"type": "boolean"}
        return {"organs": [
            {"name": "calendar", "title": "Calendar", "description": "Odile's calendar, held by the habitat. Synthetic sample data.",
             "simulated": False, "state": {"events": self.calendar, "horizon_days": 60, "now": iso(now())},
             "owner_actions": {
                 "add": {"description": "Add an event", "args": obj({"title": s, "start": s, "end": s, "location": s, "notes": s, "flexible": b}, ["title", "start", "end"])},
                 "move": {"description": "Move an event", "args": obj({"event_id": s, "start": s, "end": s}, ["event_id", "start", "end"])},
                 "cancel": {"description": "Cancel an event", "args": obj({"event_id": s, "reason": s}, ["event_id"])},
                 "set_flexible": {"description": "Mark an event flexible or fixed", "args": obj({"event_id": s, "flexible": b}, ["event_id", "flexible"])}}},
            {"name": "tasks", "title": "Tasks", "description": "Odile's task list, held by the habitat.",
             "simulated": False, "state": {"tasks": self.tasks},
             "owner_actions": {
                 "add": {"description": "Add a task", "args": obj({"title": s, "notes": s, "due": {"type": "string", "description": "A date, YYYY-MM-DD."}, "priority": {"type": "integer", "minimum": 1, "maximum": 3}}, ["title"])},
                 "update": {"description": "Change a task", "args": obj({"task_id": s, "title": s, "status": {"type": "string", "enum": ["open", "done", "dropped"]}, "due": {"type": ["string", "null"]}, "priority": {"type": "integer"}, "notes": s}, ["task_id"])},
                 "complete": {"description": "Mark a task done", "args": obj({"task_id": s}, ["task_id"])}}},
            {"name": "home", "title": "Home (simulated)", "description": "A stateful simulation of a small flat. No real devices are connected.",
             "simulated": True, "state": {"simulated": True, "rooms": self.rooms, "readings": self.readings},
             "owner_actions": {
                 "set": {"description": "Set a setting on any simulated device", "args": obj({"device": s, "setting": s, "value": {"type": ["number", "boolean", "string"]}}, ["device", "setting", "value"])},
                 "scene": {"description": "Apply a preset combination of simulated device settings", "args": obj({"name": {"type": "string", "enum": list(SCENES)}}, ["name"])}}},
            {"name": "vault", "title": "Vault", "description": "The knowledge vault the habitat writes notes into (a sandbox copy).",
             "simulated": False, "state": {"path": "~/.cognitive-habitat/vault", "notes": 214, "recent": self.vault_recent},
             "owner_actions": {}},
        ]}

    def device(self, dev_id):
        for room in self.rooms:
            for d in room["devices"]:
                if d["id"] == dev_id:
                    return d
        raise ValueError(f"no device {dev_id}")

    def owner_act(self, organ, action, args, actor="owner", mission_id=None, session_id=None) -> dict:
        """Mirrors the real organs' owner actions and their ``world.changed`` detail keys."""
        def task(tid):
            return next(x for x in self.tasks if x["id"] == tid)

        def event(eid):
            return next(x for x in self.calendar if x["id"] == eid)

        if organ == "tasks" and action == "add":
            t = {"id": nid("tsk"), "title": str(args["title"]), "notes": str(args.get("notes") or ""), "due": args.get("due"),
                 "status": "open", "priority": int(args.get("priority") or 2), "created_by": actor, "created_at": iso(now()),
                 "updated_at": iso(now()), "completed_at": None}
            self.tasks.append(t)
            out, changes = t, [("task_added", {"task_id": t["id"], "title": t["title"], "due": t["due"]})]
        elif organ == "tasks" and action in ("complete", "update"):
            t = task(args["task_id"])
            new = {"status": "done"} if action == "complete" else {k: v for k, v in args.items() if k != "task_id"}
            diff = {k: {"from": t.get(k), "to": v} for k, v in new.items() if t.get(k) != v}
            t.update(new, updated_at=iso(now()))
            out, changes = t, [("task_updated", {"task_id": t["id"], "title": t["title"], "changes": diff})]
        elif organ == "home" and action == "set":
            d = self.device(args["device"])
            old = d["state"].get(args["setting"])
            if args["setting"] not in d["state"]:
                raise ValueError(f"{d['id']} has no setting {args['setting']!r}")
            d["state"][args["setting"]] = args["value"]
            out, changes = d, [("device_set", {"device": d["id"], "setting": args["setting"], "from": old, "to": args["value"]})]
        elif organ == "home" and action == "scene":
            if args.get("name") not in SCENES:
                raise ValueError(f"unknown scene: {args.get('name')!r}")
            changes = []
            for dev, setting, value in SCENES[args["name"]]:
                d = self.device(dev)
                changes.append(("device_set", {"device": dev, "setting": setting, "from": d["state"].get(setting), "to": value}))
                d["state"][setting] = value
            out = {"scene": args["name"]}
        elif organ == "calendar" and action == "add":
            e = {"id": nid("evt"), "title": args["title"], "start": args["start"], "end": args["end"], "location": args.get("location", ""),
                 "notes": args.get("notes", ""), "flexible": bool(args.get("flexible", False)), "created_by": actor, "status": "confirmed"}
            self.calendar.append(e)
            out, changes = e, [("event_added", {"event_id": e["id"], "title": e["title"], "start": e["start"]})]
        elif organ == "calendar" and action == "move":
            e = event(args["event_id"])
            old = e["start"]
            e.update(start=args["start"], end=args["end"])
            out, changes = e, [("event_moved", {"event_id": e["id"], "title": e["title"], "from": old, "to": e["start"]})]
        elif organ == "calendar" and action == "cancel":
            e = event(args["event_id"])
            e["status"] = "cancelled"
            out, changes = e, [("event_cancelled", {"event_id": e["id"], "title": e["title"], "start": e["start"]})]
        elif organ == "calendar" and action == "set_flexible":
            e = event(args["event_id"])
            e["flexible"] = bool(args["flexible"])
            out, changes = e, [("event_flexibility_set", {"event_id": e["id"], "title": e["title"], "flexible": e["flexible"]})]
        else:
            raise ValueError(f"unknown action {organ}/{action}")
        for change, detail in changes:
            self.ledger.append(K.WORLD_CHANGED, mission_id=mission_id, session_id=session_id, actor=actor,
                               data={"organ": organ, "change": change, "detail": detail, "simulated": organ == "home"})
        return out

    # ---- a scripted, simulated inhabitant turn ------------------------------------------------------
    def next_runtime(self) -> str:
        return next(self.rotation) if self.runtime_choice == "rotate" else self.runtime_choice

    async def turn(self, thread_id: str, mission_id: str, text: str) -> None:
        L, low = self.ledger, text.lower()
        runtime = self.next_runtime()
        ses = nid("ses")
        actor = f"inhabitant:{ses}"
        mission = {"id": mission_id, "responsibility": "companion", "objective": f"Respond to the owner: {text[:60]}",
                   "state": "pending", "observation_id": None, "grant": self.responsibilities["companion"]["grant"],
                   "attempt": 0, "lease_session": None, "lease_expires": None, "dedupe_key": None,
                   "context": {"thread_id": thread_id}, "created_at": iso(now()), "updated_at": iso(now()),
                   "outcome": None, "summary": None}
        self.missions[mission_id] = mission
        L.append(K.MISSION_CREATED, mission_id=mission_id, data={"responsibility": "companion", "objective": mission["objective"],
                                                                 "observation_id": None, "grant": mission["grant"]})

        async def step(kind, **data):
            await asyncio.sleep(random.uniform(0.5, 1.1))
            if self.kill_engaged:
                raise asyncio.CancelledError
            return L.append(kind, mission_id=mission_id, session_id=ses, actor=actor, data=data)

        async def call(cap, args, *, deny=None, change=None):
            cid = nid("cap")
            await step(K.CAPABILITY_REQUESTED, call_id=cid, capability=cap, args_digest="0" * 16, args_preview=json.dumps(args))
            if deny:
                await step(K.CAPABILITY_DENIED, call_id=cid, capability=cap, rule=deny[0], reason=deny[1])
                return False
            await step(K.CAPABILITY_STARTED, call_id=cid, capability=cap)
            if change:
                await asyncio.sleep(0.3)
                self.owner_act(*change, actor=actor, mission_id=mission_id, session_id=ses)
            await step(K.CAPABILITY_COMPLETED, call_id=cid, capability=cap,
                       receipt={"id": nid("rcp"), "capability": cap, "status": "completed", "detail": args})
            return True

        async def think(note):
            cid = nid("inf")
            await step(K.INFERENCE_RESERVED, call_id=cid, model="gpt-6.2-sol", reserved_usd=0.02)
            cost = round(random.uniform(0.0015, 0.006), 4)
            self.spent += cost
            self.this_habitat += cost
            await step(K.INFERENCE_SETTLED, call_id=cid, model="gpt-6.2-sol", cost_usd=cost,
                       latency_ms=random.randint(900, 2600),
                       usage={"input_tokens": random.randint(1400, 3200), "output_tokens": random.randint(80, 300)},
                       decision=[{"type": "message", "text": note}])

        try:
            await step(K.SESSION_ISSUED, runtime=runtime, model="gpt-6.2-sol")
            mission.update(state="claimed", lease_session=ses, attempt=1)
            await step(K.MISSION_CLAIMED, attempt=1, lease_expires=iso(now() + timedelta(minutes=10)))
            await step(K.SESSION_ATTESTED, tool_names=mission["grant"]["capabilities"])
            served = [r["id"] for r in list(self.memory.values())[-4:]]
            await step(K.MEMORY_SERVED, record_ids=served)
            await think("Read the thread and the owner context, then look at the relevant organ.")
            reply = "Noted. I looked at your calendar and what the habitat holds; nothing needs changing right now."
            if any(w in low for w in ("lamp", "light")):
                dev = "bedroom_lamp" if "bed" in low else "study_lamp"
                on = not self.device(dev)["state"].get("on")
                await call("home_set", {"device": dev, "state": {"on": on}}, change=("home", "set", {"device": dev, "setting": "on", "value": on}))
                reply = f"Turned the {self.device(dev)['name'].lower()} {'on' if on else 'off'} (simulated home)."
            elif any(w in low for w in ("door", "lock", "music", "speaker")):
                dev = "front_door_lock" if ("door" in low or "lock" in low) else "living_speaker"
                args = {"device": dev, "state": {"locked": False} if dev == "front_door_lock" else {"playing": True}}
                rule, reason = "home.device-not-granted", f"{dev} is not among the devices this grant may control"
                await call("home_set", args, deny=(rule, reason))
                aid = nid("apr")
                self.approvals[aid] = {"id": aid, "mission_id": mission_id, "thread_id": thread_id, "capability": "home_set",
                                       "args_preview": json.dumps(args), "rule": rule, "reason": reason, "state": "pending",
                                       "requested_at": iso(now()), "decided_at": None, "session_id": ses, "args": args, "outcome": None}
                await step(K.APPROVAL_REQUESTED, approval_id=aid, capability="home_set", rule=rule, reason=reason,
                           args_preview=json.dumps(args))
                reply = f"I am not permitted to change the {self.device(dev)['name'].lower()}. I have asked you for approval; it is waiting under Authority."
            elif any(w in low for w in ("task", "remind", "todo")):
                title = text.split(":", 1)[-1].strip()[:80] or "Follow up"
                await call("task_add", {"title": title}, change=("tasks", "add", {"title": title}))
                reply = f"Added a task: '{title}'."
            elif any(w in low for w in ("sleep", "tired", "hrv")):
                await call("memory_search", {"domain": "sleep", "since": "14d"})
                vals = [float(t[6:]) for r in self.memory.values() if r["subject"] == "sleep:duration" for t in r["tags"] if t.startswith("value:")]
                reply = (f"Over the last {len(vals)} nights you averaged {sum(vals)/len(vals):.1f} h, and the last three "
                         f"were shorter. I have proposed an interpretation about late screens for you to accept or reject.")
            else:
                await call("calendar_view", {"days": 2})
                nxt = sorted((e for e in self.calendar if e["start"] > iso(now()) and e["status"] == "confirmed"), key=lambda e: e["start"])
                if nxt:
                    reply = f"Next on your calendar: {nxt[0]['title']} at {nxt[0]['start'][11:16]} UTC. " + reply.split(". ", 1)[1]
            await think("Answer briefly with what was found.")
            await asyncio.sleep(0.4)
            self.add_message(thread_id, "inhabitant", reply, mission_id=mission_id, session_id=ses, runtime=runtime)
            await step(K.MISSION_REPORTED, outcome="done", summary=reply[:120])
            mission.update(state="completed", outcome="done", summary=reply)
            await step(K.MISSION_COMPLETED)
            await step(K.SESSION_EXITED, exit_code=0)
        except asyncio.CancelledError:
            mission["state"] = "pending"

    async def carry_out(self, approval: dict) -> None:
        """Simulated: after approval, an inhabitant performs exactly the approved request and tells the owner."""
        ses = nid("ses")
        actor = f"inhabitant:{ses}"
        mid = approval["mission_id"]
        await asyncio.sleep(0.8)
        runtime = self.next_runtime()
        self.ledger.append(K.SESSION_ISSUED, mission_id=mid, session_id=ses, actor=actor, data={"runtime": runtime, "model": "gpt-6.2-sol"})
        await asyncio.sleep(0.8)
        args = json.loads(approval["args_preview"])
        cid = nid("cap")
        self.ledger.append(K.CAPABILITY_REQUESTED, mission_id=mid, session_id=ses, actor=actor,
                           data={"call_id": cid, "capability": approval["capability"], "args_digest": "0" * 16, "args_preview": approval["args_preview"]})
        approval.update(state="used", outcome="carried out")
        self.ledger.append(K.APPROVAL_USED, mission_id=mid, actor="habitat",
                           data={"approval_id": approval["id"], "call_id": cid, "outcome": "carried out"})
        for setting, value in args["state"].items():
            self.owner_act("home", "set", {"device": args["device"], "setting": setting, "value": value},
                           actor=actor, mission_id=mid, session_id=ses)
        self.ledger.append(K.CAPABILITY_COMPLETED, mission_id=mid, session_id=ses, actor=actor,
                           data={"call_id": cid, "capability": approval["capability"], "receipt": {"status": "completed"}})
        await asyncio.sleep(0.6)
        self.add_message(approval.get("thread_id") or self.notices_id, "inhabitant",
                         f"You approved it, so I did exactly that once: {self.device(args['device'])['name']} is now "
                         f"{json.dumps(self.device(args['device'])['state'])} (simulated home).",
                         mission_id=mid, session_id=ses, runtime=runtime)
        self.add_message(approval.get("thread_id") or self.notices_id, "habitat",
                         f"You approved the request to {approval['capability']} ({json.dumps(args)}). It was carried out.",
                         mission_id=mid)
        self.missions.get(mid, {})["state"] = "completed"
        self.ledger.append(K.SESSION_EXITED, mission_id=mid, session_id=ses, actor=actor, data={"exit_code": 0})


# ---------------------------------------------------------------------------------------------- app
def J(value: Any, status: int = 200) -> Response:
    return Response(json.dumps(value, default=str, ensure_ascii=False), status_code=status, media_type="application/json")


async def body(request: Request) -> dict:
    try:
        b = await request.json()
        return b if isinstance(b, dict) else {}
    except Exception:
        return {}


def build_app(stub: Stub | None = None) -> Starlette:
    st = stub or Stub()
    tasks: set[asyncio.Task] = set()

    def spawn(coro):
        t = asyncio.ensure_future(coro)
        tasks.add(t)
        t.add_done_callback(tasks.discard)

    async def kill(reason: str) -> dict:
        st.kill_engaged = True
        st.ledger.append(K.KILL_TRIGGERED, actor="owner", data={"reason": reason})
        revoked = [m["lease_session"] for m in st.missions.values() if m["state"] == "claimed" and m["lease_session"]]
        for t in list(tasks):
            t.cancel()
        rep = {"reason": reason, "sessions_revoked": revoked, "calls_cancelled": [], "processes_terminated": [],
               "missions_released": [], "duration_ms": 9}
        st.ledger.append(K.KILL_COMPLETED, data=rep)
        return rep

    def reset() -> None:
        st.kill_engaged = False
        st.ledger.append(K.KILL_RESET, actor="owner")

    async def threads(request: Request):
        if request.method == "POST":
            b = await body(request)
            return J(st.open_thread(str(b.get("title") or "New conversation")))
        out = []
        for t in sorted(st.threads.values(), key=lambda t: t["updated_at"], reverse=True):
            msgs = st.messages[t["id"]]
            out.append({**t, "last": msgs[-1] if msgs else None})
        return J(out)

    async def thread(request: Request):
        tid = request.path_params["id"]
        if tid not in st.threads:
            return J({"error": "no such thread"}, 404)
        return J({"thread": st.threads[tid], "messages": st.messages[tid]})

    async def post_message(request: Request):
        tid = request.path_params["id"]
        text = str((await body(request)).get("text") or "").strip()
        if tid not in st.threads or not text:
            return J({"error": "bad request"}, 400)
        msg = st.add_message(tid, "owner", text)
        if not st.kill_engaged:
            spawn(st.turn(tid, msg["mission_id"], text))
        return J({"message": msg, "mission_id": msg["mission_id"]})

    async def conv_runtime(request: Request):
        rt = str((await body(request)).get("runtime") or "rotate")
        if rt != "rotate" and rt not in st.state()["runtimes"] + ["scripted"]:
            return J({"error": "unknown runtime"}, 400)
        st.runtime_choice = rt
        return J({"conversation_runtime": rt})

    async def domains(request: Request):
        agg: dict[str, dict] = {}
        for r in st.memory.values():
            if r["status"] in ("retracted", "superseded"):
                continue
            a = agg.setdefault(r["domain"], {"domain": r["domain"], "count": 0, "proposed": 0, "latest": None})
            a["count"] += 1
            a["proposed"] += r["status"] == "proposed"
            ts = r["occurred_at"] or r["created_at"]
            a["latest"] = max(a["latest"] or ts, ts)
        return J(sorted(agg.values(), key=lambda a: a["latest"] or "", reverse=True))

    async def memory(request: Request):
        if request.method == "POST":
            b = await body(request)
            if not b.get("statement") or not b.get("domain"):
                return J({"error": "domain and statement are required"}, 400)
            r = st.add_record(b.get("kind") or "self_report", str(b["domain"]), str(b.get("subject") or b["domain"] + ":stated"),
                              str(b["statement"]), "owner", occurred_at=now())
            st.ledger.append(K.MEMORY_ADDED, actor="owner", data={"record_id": r["id"], "kind": r["kind"], "domain": r["domain"], "source": "owner"})
            return J(r)
        q = request.query_params
        statuses = (q.get("status") or "active,proposed").split(",")
        rows = [r for r in st.memory.values() if r["status"] in statuses]
        if q.get("domain"):
            rows = [r for r in rows if r["domain"] == q["domain"]]
        if q.get("kind"):
            rows = [r for r in rows if r["kind"] in q["kind"].split(",")]
        if q.get("q"):
            needle = q["q"].lower()
            rows = [r for r in rows if needle in (r["subject"] + " " + r["statement"] + " " + " ".join(r["tags"])).lower()]
        rows.sort(key=lambda r: r["occurred_at"] or r["created_at"], reverse=True)
        return J(rows[: int(q.get("limit") or 200)])

    async def memory_one(request: Request):
        r = st.memory.get(request.path_params["id"])
        return J(r) if r else J({"error": "not found"}, 404)

    def revise(status):
        async def handler(request: Request):
            r = st.memory.get(request.path_params["id"])
            if not r:
                return J({"error": "not found"}, 404)
            r["status"] = status
            st.ledger.append(K.MEMORY_REVISED, actor="owner", data={"record_id": r["id"], "status": status})
            return J(r)
        return handler

    async def ingest(request: Request):
        b = await body(request)
        name, content = str(b.get("filename") or "upload.txt"), str(b.get("content") or "")
        lines = [ln.strip() for ln in content.splitlines() if ln.strip()][:20]
        ids = []
        for ln in lines:
            r = st.add_record("self_report", "journal", "journal:" + name, ln[:300], name, occurred_at=now())
            st.ledger.append(K.MEMORY_ADDED, actor="owner", data={"record_id": r["id"], "kind": r["kind"], "domain": "journal", "source": name})
            ids.append(r["id"])
        return J({"added": len(ids), "records": ids,
                  "diagnostics": [] if ids else ["file was empty"]} | ({"note": "stub: each non-empty line became one journal record"}))

    async def world(request: Request):
        return J(st.world())

    async def world_act(request: Request):
        try:
            return J(st.owner_act(request.path_params["organ"], request.path_params["action"], await body(request)))
        except (ValueError, KeyError, StopIteration) as e:
            return J({"error": str(e) or "bad request"}, 400)

    async def capabilities(request: Request):
        caps = [
            ("say", "core", "Speak to the owner", False, False), ("conversation_history", "core", "Read recent turns of the thread", False, False),
            ("orient", "core", "Receive the mission and owner context", False, False), ("remember", "core", "Propose an interpretation", False, False),
            ("flag", "core", "Raise a flag for the owner", False, False), ("checkpoint", "core", "Record progress", False, False),
            ("report", "core", "Report the outcome", False, False), ("source_read", "core", "Read the mission's source", False, False),
            ("memory_search", "life", "Search what the habitat holds about the owner", False, False),
            ("calendar_view", "calendar", "Read the calendar", False, False), ("calendar_move", "calendar", "Move a flexible event", True, False),
            ("task_list", "tasks", "Read the task list", False, False), ("task_add", "tasks", "Add a task", True, False),
            ("task_raise", "tasks", "Raise a task for the owner", True, False),
            ("home_view", "home", "Read the simulated home", False, True), ("home_set", "home", "Change a device in the simulated home", True, True),
            ("vault_search", "vault", "Search the vault", False, False), ("vault_read", "vault", "Read a vault note", False, False),
            ("vault_write_note", "vault", "Create a note in the vault", True, False),
            ("web_search", "web", "Search the web (fixture provider)", False, False), ("web_fetch", "web", "Fetch a web page (fixture provider)", False, False),
        ]
        return J([{"name": n, "domain": d, "description": desc, "effectful": eff, "simulated": sim, "input_schema": {"type": "object"},
                   "granted_to": [r["name"] for r in st.responsibilities.values() if n in r["grant"]["capabilities"]]}
                  for n, d, desc, eff, sim in caps])

    async def responsibilities(request: Request):
        out = []
        for r in st.responsibilities.values():
            counts = {k: 0 for k in ("pending", "claimed", "completed", "failed", "blocked")}
            for m in st.missions.values():
                if m["responsibility"] == r["name"] and m["state"] in counts:
                    counts[m["state"]] += 1
            out.append({**r, "missions": counts})
        return J(out)

    async def resp_enabled(request: Request):
        r = st.responsibilities.get(request.path_params["name"])
        if not r:
            return J({"error": "not found"}, 404)
        r["enabled"] = bool((await body(request)).get("enabled"))
        st.ledger.append(K.NOTE, actor="owner", data={"message": f"{r['name']} {'enabled' if r['enabled'] else 'disabled'}"})
        return J(r)

    async def resp_run(request: Request):
        r = st.responsibilities.get(request.path_params["name"])
        if not r:
            return J({"error": "not found"}, 404)
        if not r["enabled"] or "detect" not in r["triggers"]:
            return J({"created": []})
        mid = nid("mis")
        st.ledger.append(K.TRIGGER_FIRED, data={"responsibility": r["name"], "dedupe_key": mid, "objective": "Brief the owner", "context": {"trigger": "manual"}})
        st.missions[mid] = {"id": mid, "responsibility": r["name"], "objective": "Brief the owner on what changed", "state": "completed",
                            "observation_id": None, "grant": r["grant"], "attempt": 1, "lease_session": None, "lease_expires": None,
                            "dedupe_key": mid, "context": {"trigger": "manual"}, "created_at": iso(now()), "updated_at": iso(now()),
                            "outcome": "done", "summary": None}
        r["last_fired"] = iso(now())
        st.ledger.append(K.MISSION_CREATED, mission_id=mid, data={"responsibility": r["name"], "objective": "Brief the owner", "observation_id": None, "grant": r["grant"]})

        async def brief():
            await asyncio.sleep(1.2)
            ses = nid("ses")
            rt = st.next_runtime()
            st.ledger.append(K.SESSION_ISSUED, mission_id=mid, session_id=ses, actor=f"inhabitant:{ses}", data={"runtime": rt, "model": "gpt-6.2-sol"})
            await asyncio.sleep(1.0)
            overdue = [t for t in st.tasks if t["status"] == "open" and (t["due"] or "9") < iso(now())]
            st.add_message(st.notices_id, "inhabitant", f"Morning: {len(overdue)} overdue task(s); the first fixed event today is the supervision at 09:30.",
                           mission_id=mid, session_id=ses, runtime=rt)
            st.ledger.append(K.MISSION_COMPLETED, mission_id=mid)
            st.ledger.append(K.SESSION_EXITED, mission_id=mid, session_id=ses, actor=f"inhabitant:{ses}", data={"exit_code": 0})
        spawn(brief())
        return J({"created": [mid]})

    async def missions(request: Request):
        q = request.query_params
        rows = sorted(st.missions.values(), key=lambda m: m["created_at"], reverse=True)
        if q.get("state"):
            rows = [m for m in rows if m["state"] == q["state"]]
        return J(rows[: int(q.get("limit") or 50)])

    async def approvals(request: Request):
        want = request.query_params.get("state")
        rows = sorted(st.approvals.values(), key=lambda a: a["requested_at"], reverse=True)
        return J([a for a in rows if not want or a["state"] in want.split(",")])

    def decide(granted: bool):
        async def handler(request: Request):
            a = st.approvals.get(request.path_params["id"])
            if not a or a["state"] != "pending":
                return J({"error": "not pending"}, 409)
            a["state"], a["decided_at"] = ("granted" if granted else "denied"), iso(now())
            st.ledger.append(K.APPROVAL_GRANTED if granted else K.APPROVAL_DENIED, mission_id=a["mission_id"], actor="owner",
                             data={"approval_id": a["id"]})
            if granted and not st.kill_engaged:
                spawn(st.carry_out(a))
            return J(a)
        return handler

    routes = create_console_routes(ledger=st.ledger, state=st.state, kill=kill, reset=reset)
    routes += [
        Route("/api/threads", threads, methods=["GET", "POST"]),
        Route("/api/threads/{id}", thread, methods=["GET"]),
        Route("/api/threads/{id}/messages", post_message, methods=["POST"]),
        Route("/api/conversation/runtime", conv_runtime, methods=["POST"]),
        Route("/api/memory/domains", domains, methods=["GET"]),
        Route("/api/memory", memory, methods=["GET", "POST"]),
        Route("/api/memory/{id}", memory_one, methods=["GET"]),
        Route("/api/memory/{id}/accept", revise("active"), methods=["POST"]),
        Route("/api/memory/{id}/reject", revise("retracted"), methods=["POST"]),
        Route("/api/memory/{id}/retract", revise("retracted"), methods=["POST"]),
        Route("/api/ingest", ingest, methods=["POST"]),
        Route("/api/world", world, methods=["GET"]),
        Route("/api/world/{organ}/{action}", world_act, methods=["POST"]),
        Route("/api/capabilities", capabilities, methods=["GET"]),
        Route("/api/responsibilities", responsibilities, methods=["GET"]),
        Route("/api/responsibilities/{name}/enabled", resp_enabled, methods=["POST"]),
        Route("/api/responsibilities/{name}/run", resp_run, methods=["POST"]),
        Route("/api/missions", missions, methods=["GET"]),
        Route("/api/approvals", approvals, methods=["GET"]),
        Route("/api/approvals/{id}/approve", decide(True), methods=["POST"]),
        Route("/api/approvals/{id}/deny", decide(False), methods=["POST"]),
    ]
    app = Starlette(routes=routes)
    app.state.stub = st
    return app


if __name__ == "__main__":
    import uvicorn

    ap = argparse.ArgumentParser(description="DEVELOPMENT STUB of the habitat owner API")
    ap.add_argument("--port", type=int, default=8690)
    ap.add_argument("--trace", help="also replay a recorded ledger (JSONL), e.g. traces/live/07-...jsonl")
    args = ap.parse_args()
    stub = Stub()
    if args.trace:
        stub.load_trace(args.trace)
    uvicorn.run(build_app(stub), host="127.0.0.1", port=args.port, log_level="warning")
