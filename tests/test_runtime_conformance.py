"""Runtime conformance: each real runtime, in its own process, speaks the inhabitant contract.

A real MCP server and a scripted fake model endpoint (no credentials, no spend) are served on localhost.
The runtime under test is started exactly as the supervisor starts it: an allow-listed environment with
two URLs, a token and a model id. We assert that it (1) calls tools only through MCP with its bearer
token, (2) sends inference only to the endpoint it was given, with the token and only function tools,
and (3) relays a tool refusal back to the model rather than crashing.
"""
from __future__ import annotations

import asyncio
import contextlib
import os
import socket
import sys
from pathlib import Path

import pytest
import uvicorn
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from starlette.applications import Starlette
from starlette.routing import Mount, Route

from tests.support.fake_provider import scripted_responses

TOKEN = "hab_conformance_token"   # secret-guard: allow
SRC = str(Path(__file__).resolve().parents[1] / "src")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextlib.asynccontextmanager
async def serve(app, port: int):
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="on"))
    task = asyncio.create_task(server.serve())
    for _ in range(200):
        if server.started:
            break
        await asyncio.sleep(0.02)
    try:
        yield
    finally:
        server.should_exit = True
        await task


def build_app(tool_log: list[dict], model_log: list[dict]) -> Starlette:
    mcp = MCPServer("conformance", log_level="WARNING")

    def bearer(ctx: Context) -> str:
        return (ctx.headers or {}).get("authorization", "")

    async def orient(ctx: Context) -> str:
        tool_log.append({"tool": "orient", "auth": bearer(ctx)})
        return '{"mission": "conformance"}'

    async def vault_write_note(path: str, content: str, ctx: Context) -> str:
        tool_log.append({"tool": "vault_write_note", "auth": bearer(ctx), "path": path})
        raise ToolError("Refused by habitat policy [vault.path_jail]: path escapes the vault.")

    async def report(outcome: str, summary: str, ctx: Context) -> str:
        tool_log.append({"tool": "report", "auth": bearer(ctx), "outcome": outcome})
        return '{"recorded": true}'

    for fn in (orient, vault_write_note, report):
        mcp.add_tool(fn, name=fn.__name__, description=f"conformance tool {fn.__name__}", structured_output=False)

    plan = [("orient", {}), ("vault_write_note", {"path": "../escape.md", "content": "x"}),
            ("report", {"outcome": "done", "summary": "ok"})]

    @contextlib.asynccontextmanager
    async def lifespan(app):
        async with mcp.session_manager.run():
            yield

    return Starlette(
        routes=[Route("/v1/responses", scripted_responses(plan, seen=model_log), methods=["POST"]),
                Mount("/", app=mcp.streamable_http_app())],
        lifespan=lifespan,
    )


@pytest.mark.parametrize("module", ["habitat.inhabitants.runtimes.openai_agents", "habitat.inhabitants.runtimes.reference",
                                    "habitat.inhabitants.runtimes.pydantic_ai_runtime"])
async def test_runtime_speaks_the_inhabitant_contract(module, tmp_path):
    if module.endswith("pydantic_ai_runtime"):
        pytest.importorskip("pydantic_ai", reason='optional runtime: pip install -e ".[pydantic-ai]"')
    tool_log: list[dict] = []
    model_log: list[dict] = []
    port = _free_port()
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "PATH", "TEMP", "TMP") if k in os.environ}
    env.update({
        "PYTHONPATH": SRC, "PYTHONIOENCODING": "utf-8", "OPENAI_AGENTS_DISABLE_TRACING": "1",
        "HABITAT_MCP_URL": f"http://127.0.0.1:{port}/mcp", "HABITAT_INFERENCE_URL": f"http://127.0.0.1:{port}/v1",
        "HABITAT_SESSION_TOKEN": TOKEN, "HABITAT_MODEL": "fake-model", "HABITAT_REASONING_EFFORT": "none",
        "HABITAT_MAX_TURNS": "12",
    })
    async with serve(build_app(tool_log, model_log), port):
        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-m", module, env=env, cwd=str(tmp_path),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=90)

    text = out.decode("utf-8", "replace")
    assert proc.returncode == 0, text
    # action channel: every tool call arrived over MCP carrying the session token
    assert [t["tool"] for t in tool_log] == ["orient", "vault_write_note", "report"], text
    assert all(t["auth"] == f"Bearer {TOKEN}" for t in tool_log)
    # thought channel: every model request came to the endpoint we gave it, with the token, and only function tools
    assert len(model_log) == 4
    for seen in model_log:
        assert seen["headers"]["authorization"] == f"Bearer {TOKEN}"
        assert seen["body"]["model"] == "fake-model"
        assert seen["body"].get("stream") in (None, False)
        assert seen["body"]["tools"] and all(t["type"] == "function" for t in seen["body"]["tools"])
        assert {t["name"] for t in seen["body"]["tools"]} == {"orient", "vault_write_note", "report"}
    # the refusal reached the model as a tool result (it carried on to `report`), and the reason text was relayed
    last_input = model_log[-1]["body"]["input"]
    relayed = [i.get("output") for i in last_input if isinstance(i, dict) and i.get("type") == "function_call_output"]
    assert any("vault.path_jail" in str(o) for o in relayed), relayed
