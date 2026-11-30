"""Test harness: a complete habitat on a real localhost port, with no credentials.

``live_habitat`` builds the real composition (every package, real SQLite, real git vault, real MCP surface,
real gateway, real supervisor) with the fixture web provider and — where a model is needed — the scripted
fake provider from ``fake_provider``. Nothing here is mocked inside the habitat itself.
"""
from __future__ import annotations

import contextlib
import socket
from pathlib import Path

import httpx2

from habitat.app import build_habitat, create_app
from habitat.cli import serving
from habitat.config import Settings
from habitat.inhabitants import Supervisor
from habitat.kernel import Habitat
from habitat.world import seed_world

SOURCES = Path(__file__).resolve().parents[1] / "fixtures" / "sources"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def offline_settings(tmp_path: Path, **overrides) -> Settings:
    s = Settings(home=tmp_path / "home", port=free_port(), provider="none", web_provider="fixture",
                 runtimes=["scripted"], spend_store=tmp_path / "spend.db", spend_ceiling_usd=1.0)
    for key, value in overrides.items():
        setattr(s, key, value)
    return s


@contextlib.asynccontextmanager
async def live_habitat(settings: Settings, *, profile: str = "researcher"):
    """Yields (habitat, supervisor). The supervisor loop is NOT running: tests drive it with step()/drain()."""
    habitat: Habitat = build_habitat(settings, mode="offline-demo")
    seed_world(settings.home, habitat.memory, profile=profile)
    supervisor = Supervisor(habitat, runtimes=settings.runtimes)
    app = create_app(habitat, supervisor=None)
    async with serving(app, settings):
        try:
            yield habitat, supervisor
        finally:
            await supervisor.terminate_all()
    habitat.db.close()


def drop(settings: Settings, name: str, *, as_name: str | None = None, data: bytes | None = None) -> Path:
    settings.inbox_path.mkdir(parents=True, exist_ok=True)
    target = settings.inbox_path / (as_name or name)
    target.write_bytes(data if data is not None else (SOURCES / name).read_bytes())
    return target


async def mcp_call(settings: Settings, token: str, tool: str, **args) -> tuple[bool, str]:
    """Call a habitat tool over the real MCP HTTP surface as an inhabitant would. Returns (ok, text)."""
    from mcp import Client
    from mcp.client.streamable_http import streamable_http_client

    async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"},
                                  timeout=httpx2.Timeout(30.0, read=120.0)) as http, \
            Client(streamable_http_client(f"{settings.base_url}/mcp", http_client=http)) as mcp:
        result = await mcp.call_tool(tool, args)
        text = "\n".join(getattr(b, "text", "") for b in (result.content or []))
        return (not getattr(result, "is_error", False)), text
