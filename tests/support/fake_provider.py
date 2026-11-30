"""A scripted stand-in for the model provider's ``POST /responses`` endpoint.

SIMULATED — used only by tests and the runtime conformance check, never by a demonstration that claims
model-backed execution. It lets the *real* runtimes (Agents SDK, reference loop) run end to end with no
credentials and no spend: the fake "model" simply calls a fixed sequence of tools and then stops.
"""
from __future__ import annotations

import json
import time
import uuid
from typing import Any, Callable

from starlette.requests import Request
from starlette.responses import JSONResponse

Step = tuple[str, dict[str, Any]]            # (tool name, arguments)


def _response(model: str, output: list[dict[str, Any]], *, input_tokens: int = 1200, output_tokens: int = 60) -> dict:
    return {
        "id": f"resp_{uuid.uuid4().hex}", "object": "response", "created_at": int(time.time()),
        "status": "completed", "model": model, "output": output, "parallel_tool_calls": False,
        "tool_choice": "auto", "tools": [], "error": None, "incomplete_details": None, "instructions": None,
        "metadata": {}, "temperature": 1.0, "top_p": 1.0,
        "usage": {"input_tokens": input_tokens, "input_tokens_details": {"cached_tokens": 0},
                  "output_tokens": output_tokens, "output_tokens_details": {"reasoning_tokens": 0},
                  "total_tokens": input_tokens + output_tokens},
    }


def scripted_responses(plan: Callable[[list[dict[str, Any]]], list[Step]] | list[Step], *,
                       seen: list[dict] | None = None, before=None):
    """Build a Starlette endpoint. ``plan`` is a fixed list of tool calls, or a function of the tool outputs
    received so far that returns the full list (so later steps can depend on earlier results).
    ``before(step_index, body)`` is an optional async hook awaited before each response."""

    async def endpoint(request: Request) -> JSONResponse:
        body = await request.json()
        if seen is not None:
            seen.append({"headers": dict(request.headers), "body": body})
        items = body.get("input") if isinstance(body.get("input"), list) else []
        outputs = [i for i in items if isinstance(i, dict) and i.get("type") == "function_call_output"]
        steps = plan(outputs) if callable(plan) else plan
        if before is not None:                                    # test hook: e.g. hold a call "in flight"
            await before(len(outputs), body)
        if len(outputs) < len(steps):
            name, args = steps[len(outputs)]
            call = {"type": "function_call", "id": f"fc_{uuid.uuid4().hex[:24]}", "call_id": f"call_{uuid.uuid4().hex[:24]}",
                    "name": name, "arguments": json.dumps(args), "status": "completed"}
            return JSONResponse(_response(body.get("model", "fake"), [call]))
        message = {"type": "message", "id": f"msg_{uuid.uuid4().hex[:24]}", "role": "assistant", "status": "completed",
                   "content": [{"type": "output_text", "text": "Finished.", "annotations": []}]}
        return JSONResponse(_response(body.get("model", "fake"), [message]))

    return endpoint


def tool_output_json(item: dict[str, Any]) -> Any:
    """Decode a ``function_call_output`` item's payload (runtimes send a string, sometimes a list of parts)."""
    out = item.get("output")
    if isinstance(out, list):
        out = "".join(p.get("text", "") for p in out if isinstance(p, dict))
    try:
        return json.loads(out) if isinstance(out, str) else out
    except ValueError:
        return out
