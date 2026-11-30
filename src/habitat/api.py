"""The owner API (see ``docs/API.md``): the human's side of the habitat.

Nothing here is reachable by an inhabitant — inhabitants have the MCP surface and the inference gateway,
and nothing else. These routes read habitat state and let the owner act directly: speak, state things
about themselves, accept or reject what an inhabitant proposed, change their own world, approve or deny a
request, switch a responsibility off. Every owner act that changes something is recorded in the ledger.
"""
from __future__ import annotations

import subprocess
from datetime import datetime
from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from .contracts import HabitatError, K, MemoryRecord, MissionState, NotFound, new_id, utcnow
from .kernel import Habitat


def _json(data: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(data, status_code=status)


def _err(message: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


async def _body(request: Request) -> dict[str, Any]:
    try:
        data = await request.json()
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.astimezone()


def _record(r: MemoryRecord) -> dict[str, Any]:
    return r.model_dump(mode="json")


def create_api_routes(habitat: Habitat) -> list[Route]:
    h = habitat

    # ------------------------------------------------------------------ conversation
    def _thread_view(thread) -> dict[str, Any]:
        last = h.conversations.messages(thread.id, limit=1)
        return {**thread.model_dump(mode="json"), "last": last[-1].model_dump(mode="json") if last else None}

    async def threads(request: Request) -> JSONResponse:
        if request.method == "POST":
            body = await _body(request)
            return _json(h.conversations.open_thread(title=str(body.get("title") or "")).model_dump(mode="json"))
        h.conversations.notices()                                  # the notices thread always exists
        return _json([_thread_view(t) for t in h.conversations.threads()])

    async def thread(request: Request) -> JSONResponse:
        try:
            t = h.conversations.thread(request.path_params["thread_id"])
        except NotFound:
            return _err("no such conversation", 404)
        return _json({"thread": t.model_dump(mode="json"),
                      "messages": [m.model_dump(mode="json") for m in h.conversations.messages(t.id, limit=400)]})

    async def post_message(request: Request) -> JSONResponse:
        text = str((await _body(request)).get("text") or "").strip()
        if not text:
            return _err("text is required")
        try:
            t, message, mission = h.owner_says(text, thread_id=request.path_params["thread_id"])
        except NotFound:
            return _err("no such conversation", 404)
        return _json({"message": message.model_dump(mode="json"), "mission_id": mission.id if mission else None,
                      "thread": t.model_dump(mode="json")})

    async def conversation_runtime(request: Request) -> JSONResponse:
        choice = str((await _body(request)).get("runtime") or "rotate")
        if choice != "rotate" and choice not in h.settings.runtimes:
            return _err(f"unknown runtime; choose rotate or one of {h.settings.runtimes}")
        h.conversation_runtime = choice
        h.ledger.append(K.NOTE, actor="owner", data={"message": f"owner chose who answers next: {choice}"})
        return _json({"conversation_runtime": choice})

    # ------------------------------------------------------------------ understanding
    def _life():
        return h.organs.get("life")

    async def memory_domains(request: Request) -> JSONResponse:
        fn = getattr(h.memory, "domains", None)
        return _json(fn() if callable(fn) else [])

    async def memory_list(request: Request) -> JSONResponse:
        q = request.query_params
        if request.method == "POST":
            body = await _body(request)
            statement, domain = str(body.get("statement") or "").strip(), str(body.get("domain") or "general").strip().lower()
            if not statement:
                return _err("statement is required")
            record = h.memory.add(MemoryRecord(
                id=new_id("mem"), kind="self_report", domain=domain[:40],
                subject=str(body.get("subject") or f"{domain}:stated")[:120], statement=statement[:2000],
                source="owner", occurred_at=utcnow(), tags=["stated-in-interface"]))
            return _json(_record(record))
        status = tuple(s for s in (q.get("status") or "active,proposed").split(",") if s)
        kwargs: dict[str, Any] = dict(text=q.get("q") or None, status=status, limit=min(int(q.get("limit") or 200), 1000))
        if q.get("kind"):
            kwargs["kinds"] = [q["kind"]]
        if q.get("domain"):
            kwargs["domains"] = [q["domain"]]
        if q.get("since"):
            kwargs["since"] = _dt(q["since"])
        if q.get("until"):
            kwargs["until"] = _dt(q["until"])
        try:
            records = h.memory.query(**kwargs)
        except TypeError:                                         # a memory service without domain/time filters
            for key in ("domains", "since", "until"):
                kwargs.pop(key, None)
            records = h.memory.query(**kwargs)
        records.sort(key=lambda r: (r.occurred_at or r.valid_from), reverse=True)
        return _json([_record(r) for r in records])

    async def memory_one(request: Request) -> JSONResponse:
        try:
            return _json(_record(h.memory.get(request.path_params["record_id"])))
        except HabitatError:
            return _err("no such record", 404)

    async def memory_decide(request: Request) -> JSONResponse:
        action = request.path_params["action"]
        status = {"accept": "active", "reject": "retracted", "retract": "retracted"}.get(action)
        if status is None:
            return _err("unknown action", 404)
        try:
            record = h.memory.revise(request.path_params["record_id"], status=status)
        except HabitatError:
            return _err("no such record", 404)
        h.ledger.append(K.NOTE, actor="owner", data={"message": f"owner chose to {action} record {record.id}",
                                                     "record_id": record.id, "status": record.status})
        return _json(_record(record))

    async def ingest(request: Request) -> JSONResponse:
        body = await _body(request)
        life = _life()
        fn = getattr(life, "ingest", None) if life else None
        if not callable(fn):
            return _err("no ingestion organ is attached", 404)
        filename, content = str(body.get("filename") or ""), str(body.get("content") or "")
        if not filename or not content:
            return _err("filename and content are required")
        result = fn(filename, content)
        return _json(result if isinstance(result, dict) else getattr(result, "__dict__", {"result": str(result)}))

    # ------------------------------------------------------------------ world
    def _vault_state() -> dict[str, Any]:
        root = h.settings.vault_path
        notes = [p for p in root.rglob("*.md") if ".git" not in p.parts] if root.is_dir() else []
        recent: list[dict[str, Any]] = []
        try:
            out = subprocess.run(["git", "-C", str(root), "log", "-12", "--name-only", "--format=@@%h|%cI|%s"],
                                 capture_output=True, text=True, timeout=10).stdout
            current: dict[str, Any] = {}
            for line in out.splitlines():
                if line.startswith("@@"):
                    sha, when, subject = line[2:].split("|", 2)
                    current = {"commit": sha, "committed_at": when, "by": "habitat" if subject.startswith("habitat:") else "seed"}
                elif line.strip().endswith(".md") and current:
                    recent.append({"path": line.strip(), "title": line.strip().rsplit("/", 1)[-1][:-3], **current})
        except Exception:
            pass
        return {"path": str(root), "notes": len(notes), "recent": recent[:12]}

    async def world(request: Request) -> JSONResponse:
        organs = []
        for name, organ in h.organs.items():
            try:
                state, actions = organ.state(), organ.owner_actions()
            except Exception as exc:
                state, actions = {"error": str(exc)}, {}
            organs.append({"name": name, "title": organ.title, "description": organ.description,
                           "simulated": bool(organ.simulated), "state": state, "owner_actions": actions})
        organs.append({"name": "vault", "title": "Knowledge vault", "simulated": False, "owner_actions": {},
                       "description": "A Markdown vault in a git repository. Inhabitants may only add notes under the "
                                      "folders a grant names; nothing existing is ever edited or removed.",
                       "state": _vault_state()})
        return _json({"organs": organs})

    async def world_act(request: Request) -> JSONResponse:
        organ = h.organs.get(request.path_params["organ"])
        if organ is None:
            return _err("no such organ", 404)
        try:
            return _json(organ.owner_act(request.path_params["action"], await _body(request)))
        except (ValueError, KeyError, HabitatError) as exc:
            return _err(str(exc))

    # ------------------------------------------------------------------ capabilities, responsibilities, authority
    def _triggers(resp) -> list[str]:
        out = []
        if resp.name == "vault_steward" or "inbox" in resp.tags:
            out.append("inbox")
        if resp.on_message:
            out.append("conversation")
        if resp.detect is not None:
            out.append("detect")
        return out

    async def capabilities(request: Request) -> JSONResponse:
        granted: dict[str, list[str]] = {}
        for resp in h.responsibilities:
            for name in resp.grant.capabilities:
                granted.setdefault(name, []).append(resp.name)
        return _json([{"name": s.name, "domain": s.domain, "description": s.description, "effectful": s.effectful,
                       "simulated": s.simulated, "input_schema": s.input_schema, "granted_to": granted.get(s.name, [])}
                      for s in h.tool_specs()])

    async def responsibilities(request: Request) -> JSONResponse:
        missions = h.missions.list()
        out = []
        for resp in h.responsibilities:
            mine = [m for m in missions if m.responsibility == resp.name]
            counts = {s.value: sum(1 for m in mine if m.state == s) for s in MissionState}
            last = h.db.one("SELECT MAX(fired_at) AS t FROM habitat_triggers WHERE responsibility = ?", (resp.name,))
            out.append({"name": resp.name, "description": resp.description, "triggers": _triggers(resp),
                        "interactive": resp.interactive, "grant": resp.grant.model_dump(mode="json"),
                        "enabled": h.enabled(resp.name), "missions": counts,
                        "last_fired": last["t"] if last else None})
        return _json(out)

    async def responsibility_enabled(request: Request) -> JSONResponse:
        name = request.path_params["name"]
        if name not in {r.name for r in h.responsibilities}:
            return _err("no such responsibility", 404)
        h.set_enabled(name, bool((await _body(request)).get("enabled", True)))
        return _json({"name": name, "enabled": h.enabled(name)})

    async def responsibility_run(request: Request) -> JSONResponse:
        name = request.path_params["name"]
        if name not in {r.name for r in h.responsibilities}:
            return _err("no such responsibility", 404)
        created = h.detect(only=name)
        return _json({"created": [m.id for m in created]})

    async def missions(request: Request) -> JSONResponse:
        q = request.query_params
        items = h.missions.list()
        if q.get("state"):
            items = [m for m in items if m.state.value == q["state"]]
        items.sort(key=lambda m: m.created_at, reverse=True)
        return _json([m.model_dump(mode="json") for m in items[: min(int(q.get("limit") or 100), 500)]])

    def _present_approval(a: dict[str, Any]) -> dict[str, Any]:
        from habitat.approvals import describe
        try:
            s = h.sessions.get(a["session_id"]) if a.get("session_id") else None
        except Exception:
            s = None
        return {**a, "summary": describe(a, getattr(h, "organs", {}) or {}),
                "why_refused": a["reason"],
                "requested_by": {"session": a.get("session_id"), "runtime": getattr(s, "runtime", None)}}

    async def approvals(request: Request) -> JSONResponse:
        state = request.query_params.get("state")
        return _json([_present_approval(a) for a in h.approvals.list(state=state or None)])

    async def approval_decide(request: Request) -> JSONResponse:
        action = request.path_params["action"]
        if action not in ("approve", "deny"):
            return _err("unknown action", 404)
        try:
            return _json(_present_approval(
                await h.decide_approval(request.path_params["approval_id"], granted=action == "approve")))
        except NotFound:
            return _err("no such approval", 404)

    return [
        Route("/api/threads", threads, methods=["GET", "POST"]),
        Route("/api/threads/{thread_id}", thread, methods=["GET"]),
        Route("/api/threads/{thread_id}/messages", post_message, methods=["POST"]),
        Route("/api/conversation/runtime", conversation_runtime, methods=["POST"]),
        Route("/api/memory/domains", memory_domains, methods=["GET"]),
        Route("/api/memory", memory_list, methods=["GET", "POST"]),
        Route("/api/memory/{record_id}", memory_one, methods=["GET"]),
        Route("/api/memory/{record_id}/{action}", memory_decide, methods=["POST"]),
        Route("/api/ingest", ingest, methods=["POST"]),
        Route("/api/world", world, methods=["GET"]),
        Route("/api/world/{organ}/{action}", world_act, methods=["POST"]),
        Route("/api/capabilities", capabilities, methods=["GET"]),
        Route("/api/responsibilities", responsibilities, methods=["GET"]),
        Route("/api/responsibilities/{name}/enabled", responsibility_enabled, methods=["POST"]),
        Route("/api/responsibilities/{name}/run", responsibility_run, methods=["POST"]),
        Route("/api/missions", missions, methods=["GET"]),
        Route("/api/approvals", approvals, methods=["GET"]),
        Route("/api/approvals/{approval_id}/{action}", approval_decide, methods=["POST"]),
    ]
