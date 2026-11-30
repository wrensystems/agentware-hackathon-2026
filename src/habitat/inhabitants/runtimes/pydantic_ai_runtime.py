"""Inhabitant runtime: PydanticAI.

A third-party agent framework of different lineage from the OpenAI Agents SDK (different loop, different
MCP client stack — it goes through fastmcp rather than the reference MCP client). It is here so that the
claim "any runtime that speaks the two protocols can inhabit" does not rest only on the SDK from the model
vendor and a runtime we wrote ourselves. Optional: ``pip install -e ".[pydantic-ai]"``.

As with every runtime, it is given the habitat's MCP server as its only tools and the habitat's inference
gateway as its only model endpoint, addressed with the session token. It never holds a provider key.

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
    from openai import AsyncOpenAI
    from pydantic_ai import Agent
    from pydantic_ai.exceptions import ModelHTTPError, UsageLimitExceeded
    from pydantic_ai.mcp import MCPToolset
    from pydantic_ai.models.openai import OpenAIResponsesModel, OpenAIResponsesModelSettings
    from pydantic_ai.providers.openai import OpenAIProvider
    from pydantic_ai.usage import UsageLimits

    token = os.environ[ENV_SESSION_TOKEN]
    effort = os.environ.get(ENV_REASONING_EFFORT, "medium")

    client = AsyncOpenAI(base_url=os.environ[ENV_INFERENCE_URL], api_key=token, max_retries=0, timeout=240.0)
    settings: dict = {"parallel_tool_calls": False}
    if effort not in ("", "none"):
        settings["openai_reasoning_effort"] = effort
    model = OpenAIResponsesModel(os.environ[ENV_MODEL], provider=OpenAIProvider(openai_client=client),
                                 settings=OpenAIResponsesModelSettings(**settings))
    tools = MCPToolset(os.environ[ENV_MCP_URL], headers={"Authorization": f"Bearer {token}"},
                       tool_error_behavior="failed",          # a refusal is information for the model, not a crash
                       read_timeout=600)
    agent = Agent(model, instructions=INHABITANT_PREAMBLE, toolsets=[tools])
    try:
        await agent.run("Begin.", usage_limits=UsageLimits(request_limit=int(os.environ.get(ENV_MAX_TURNS, "40"))))
    except UsageLimitExceeded:
        print("inhabitant[pydantic-ai]: turn limit reached")
        return 3
    except ModelHTTPError as exc:
        print(f"inhabitant[pydantic-ai]: model endpoint refused ({exc.status_code})")
        return 4 if exc.status_code in (401, 402, 403) else 1
    print("inhabitant[pydantic-ai]: finished")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except KeyboardInterrupt:
        sys.exit(130)
