"""Inhabitant runtime: the reference inhabitant.

A complete agent runtime in one screen, with no agent framework: a plain loop over raw HTTP to the
habitat's inference gateway, and the MCP client for tools. It shares no loop, context-handling or
tool-dispatch code with the Agents SDK runtime — which is the point. It is the conformance fixture for
the inhabitant contract: *anything that can speak these two protocols to these two sockets can inhabit.*

It is a different runtime, not a different provider: thought still flows through the same gateway.

Exit codes: 0 finished · 3 turn limit · 4 refused by the habitat (budget, policy, kill switch) · 1 other error.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys

import httpx2

from habitat.contracts.inference import (
    ENV_INFERENCE_URL,
    ENV_MAX_TURNS,
    ENV_MCP_URL,
    ENV_MODEL,
    ENV_REASONING_EFFORT,
    ENV_SESSION_TOKEN,
    INHABITANT_PREAMBLE,
)


def _tool_text(result) -> str:
    parts = [getattr(block, "text", "") for block in (result.content or [])]
    text = "\n".join(p for p in parts if p) or "(no content)"
    return f"ERROR: {text}" if getattr(result, "is_error", False) else text


async def main() -> int:
    from mcp import Client
    from mcp.client.streamable_http import streamable_http_client

    token = os.environ[ENV_SESSION_TOKEN]
    auth = {"Authorization": f"Bearer {token}"}
    effort = os.environ.get(ENV_REASONING_EFFORT, "medium")
    max_turns = int(os.environ.get(ENV_MAX_TURNS, "40"))

    async with httpx2.AsyncClient(headers=auth, timeout=httpx2.Timeout(30.0, read=600.0)) as mcp_http, \
            httpx2.AsyncClient(headers=auth, timeout=httpx2.Timeout(30.0, read=240.0)) as model_http, \
            Client(streamable_http_client(os.environ[ENV_MCP_URL], http_client=mcp_http)) as mcp:
        tools = [{"type": "function", "name": t.name, "description": t.description or "",
                  "parameters": t.input_schema} for t in (await mcp.list_tools()).tools]
        conversation: list[dict] = [{"role": "user", "content": "Begin."}]

        for _ in range(max_turns):
            body = {"model": os.environ[ENV_MODEL], "instructions": INHABITANT_PREAMBLE, "input": conversation,
                    "tools": tools, "parallel_tool_calls": False}
            if effort not in ("", "none"):
                body["reasoning"] = {"effort": effort}
            response = await model_http.post(f"{os.environ[ENV_INFERENCE_URL]}/responses", json=body)
            if response.status_code != 200:
                print(f"inhabitant[reference]: model endpoint refused ({response.status_code})")
                return 4 if response.status_code in (401, 402, 403) else 1

            output = response.json().get("output", [])
            conversation.extend(output)                           # reasoning items travel back with the tool results
            calls = [item for item in output if item.get("type") == "function_call"]
            if not calls:
                print("inhabitant[reference]: finished")
                return 0
            for call in calls:
                try:
                    arguments = json.loads(call.get("arguments") or "{}")
                    text = _tool_text(await mcp.call_tool(call["name"], arguments))
                except Exception as exc:                          # a failed tool is information for the model
                    text = f"ERROR: {type(exc).__name__}: {exc}"
                conversation.append({"type": "function_call_output", "call_id": call["call_id"], "output": text})

    print("inhabitant[reference]: turn limit reached")
    return 3


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except KeyboardInterrupt:
        sys.exit(130)
