"""HTTP surface of the console. It renders only what the ledger says; it owns no state of its own."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, AsyncIterator, Awaitable, Callable

from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from habitat.contracts.events import Ledger

_STATIC = Path(__file__).with_name("static")
_HABITAT = _STATIC / "habitat.html"   # the owner's interface, at /
_INDEX = _STATIC / "index.html"       # the activity monitor (ledger timeline, audit, replay), at /activity
HEARTBEAT_SECONDS = 15.0


def _json(value: Any, status: int = 200) -> Response:
    return Response(
        json.dumps(value, default=str, ensure_ascii=False),
        status_code=status,
        media_type="application/json",
    )


def _int(value: str | None, default: int | None) -> int | None:
    try:
        return int(value) if value not in (None, "") else default
    except ValueError:
        return default


def create_console_routes(
    *,
    ledger: Ledger,
    state: Callable[[], dict],
    kill: Callable[[str], Awaitable[dict]],
    reset: Callable[[], None] | None = None,
    trace: Callable[[], list[dict]] | None = None,
    heartbeat_seconds: float = HEARTBEAT_SECONDS,
) -> list[Route]:
    async def habitat_page(request: Request) -> Response:
        return HTMLResponse(_HABITAT.read_text(encoding="utf-8"), headers={"Cache-Control": "no-store"})

    async def index(request: Request) -> Response:
        return HTMLResponse(_INDEX.read_text(encoding="utf-8"), headers={"Cache-Control": "no-store"})

    async def sse(request: Request) -> Response:
        after = _int(request.query_params.get("after"), None)
        if after is None:
            after = _int(request.headers.get("last-event-id"), None)

        async def stream() -> AsyncIterator[str]:
            sub = ledger.subscribe(after_seq=after)
            it = sub.__aiter__()
            pending: asyncio.Future | None = None
            try:
                yield "retry: 2000\n: connected\n\n"
                while True:
                    if pending is None:
                        pending = asyncio.ensure_future(it.__anext__())
                    done, _ = await asyncio.wait({pending}, timeout=heartbeat_seconds)
                    if not done:
                        yield ": heartbeat\n\n"
                        continue
                    task, pending = pending, None
                    try:
                        event = task.result()
                    except StopAsyncIteration:
                        return
                    yield f"id: {event.seq}\ndata: {event.model_dump_json()}\n\n"
            finally:
                if pending is not None:
                    pending.cancel()
                sub.close()

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    async def api_state(request: Request) -> Response:
        return _json(state())

    async def api_events(request: Request) -> Response:
        q = request.query_params
        events = ledger.read(
            after_seq=_int(q.get("after"), 0) or 0,
            mission_id=q.get("mission_id") or None,
            limit=_int(q.get("limit"), None),
        )
        return _json([e.model_dump(mode="json") for e in events])

    async def api_kill(request: Request) -> Response:
        reason = "console kill switch"
        try:
            body = await request.json()
            if isinstance(body, dict) and body.get("reason"):
                reason = str(body["reason"])
        except Exception:  # no body, or not JSON: keep the default reason
            pass
        report = await kill(reason)
        if hasattr(report, "model_dump"):
            report = report.model_dump(mode="json")
        return _json(report)

    async def api_kill_reset(request: Request) -> Response:
        if reset is None:
            return JSONResponse({"error": "reset not available"}, status_code=404)
        reset()
        return JSONResponse({"ok": True})

    async def api_trace(request: Request) -> Response:
        if trace is None or state().get("mode") != "replay":
            return JSONResponse({"error": "not in replay mode"}, status_code=404)
        return _json(trace())

    return [
        Route("/", habitat_page, methods=["GET"]),
        Route("/activity", index, methods=["GET"]),
        Route("/events", sse, methods=["GET"]),
        Route("/api/state", api_state, methods=["GET"]),
        Route("/api/events", api_events, methods=["GET"]),
        Route("/api/kill", api_kill, methods=["POST"]),
        Route("/api/kill/reset", api_kill_reset, methods=["POST"]),
        Route("/api/trace", api_trace, methods=["GET"]),
    ]
