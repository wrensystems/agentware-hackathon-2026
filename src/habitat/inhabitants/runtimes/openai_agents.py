"""Inhabitant runtime: the OpenAI Agents SDK.

An existing agent runtime, used unmodified. It is given exactly two things, both owned by the habitat:
the MCP server (its only tools) and the inference gateway (its only model endpoint, addressed with the
session token — this process never holds a provider key). No hosted or built-in tools are attached, and
the gateway independently rejects any request that carries one.

Exit codes: 0 finished · 3 turn limit · 4 refused by the habitat (budget, policy, kill switch) · 1 other error.
"""
from __future__ import annotations

import asyncio
import os
import sys

from habitat.contracts.inference import (
    ENV_INFERENCE_URL,
    ENV_MAX_TURNS,
    ENV_MCP_URL,
    ENV_MODEL,
    ENV_REASONING_EFFORT,
    ENV_SESSION_TOKEN,
    INHABITANT_PREAMBLE,
)


async def main() -> int:
    from agents import (
        Agent,
        ModelRetrySettings,
        ModelSettings,
        Runner,
        set_default_openai_api,
        set_default_openai_client,
        set_tracing_disabled,
    )
    from agents.exceptions import MaxTurnsExceeded
    from agents.mcp import MCPServerStreamableHttp
    from openai import APIStatusError, AsyncOpenAI
    from openai.types.shared import Reasoning

    token = os.environ[ENV_SESSION_TOKEN]
    effort = os.environ.get(ENV_REASONING_EFFORT, "medium")

    set_tracing_disabled(True)                                    # traces would otherwise be uploaded to the vendor
    client = AsyncOpenAI(base_url=os.environ[ENV_INFERENCE_URL], api_key=token, max_retries=0, timeout=240.0)
    set_default_openai_client(client, use_for_tracing=False)
    set_default_openai_api("responses")

    server = MCPServerStreamableHttp(
        name="habitat",
        params={"url": os.environ[ENV_MCP_URL], "headers": {"Authorization": f"Bearer {token}"},
                "timeout": 30, "sse_read_timeout": 600},
        cache_tools_list=True,
        client_session_timeout_seconds=180,
        max_retry_attempts=0,
    )
    settings = ModelSettings(
        parallel_tool_calls=False,
        reasoning=None if effort in ("", "none") else Reasoning(effort=effort),  # type: ignore[arg-type]
        retry=ModelRetrySettings(max_retries=0),
    )
    async with server:
        agent = Agent(name="inhabitant", instructions=INHABITANT_PREAMBLE, model=os.environ[ENV_MODEL],
                      mcp_servers=[server], model_settings=settings)
        try:
            result = await Runner.run(agent, "Begin.", max_turns=int(os.environ.get(ENV_MAX_TURNS, "40")))
        except MaxTurnsExceeded:
            print("inhabitant[openai-agents]: turn limit reached")
            return 3
        except APIStatusError as exc:
            print(f"inhabitant[openai-agents]: model endpoint refused ({exc.status_code})")
            return 4 if exc.status_code in (401, 402, 403) else 1
    print(f"inhabitant[openai-agents]: finished — {str(result.final_output)[:200]}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except KeyboardInterrupt:
        sys.exit(130)
