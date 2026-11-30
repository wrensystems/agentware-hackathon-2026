"""Composition root: build one habitat from settings, and expose it as one ASGI application.

Everything is wired here and nowhere else. Packages do not import each other; they receive what they
need. One process, one port, four faces: the inhabitant surface (MCP), the inference gateway, the
supervisor loop, and the owner's console.
"""
from __future__ import annotations

import asyncio
import contextlib
import dataclasses
from typing import Any, Callable

from starlette.applications import Starlette
from starlette.routing import Mount

from .capabilities import build_capabilities
from .config import Settings
from .contracts import Budget
from .console import create_console_routes
from .gateway import create_gateway_routes, create_spend_ledger, default_prices
from .governance import create_governance
from .inhabitants import Supervisor
from .kernel import Habitat
from .ledger import open_ledger
from .memory import create_memory
from .missions import create_missions
from .perception import create_inbox_watcher, create_observation_store
from .responsibilities import vault_steward
from .store import Database
from .surface import create_surface
from .web import create_web_provider


def build_habitat(settings: Settings, *, mode: str = "live", labels: list[str] | None = None) -> Habitat:
    settings.home.mkdir(parents=True, exist_ok=True)
    settings.inbox_path.mkdir(parents=True, exist_ok=True)
    db = Database(settings.db_path)
    ledger = open_ledger(db)
    missions = create_missions(db, ledger)
    memory = create_memory(db, ledger)
    observations = create_observation_store(db, ledger)
    watcher = create_inbox_watcher(settings.inbox_path, observations)
    gov = create_governance(db, ledger, missions, vault_root=settings.vault_path)
    web = create_web_provider(settings)
    spend = create_spend_ledger(settings.spend_store, ceiling_usd=settings.spend_ceiling_usd)
    capabilities = build_capabilities(vault_root=settings.vault_path, web=web, facts=gov.facts, ledger=ledger)

    banners = list(labels or [])
    if web.name == "fixture" and mode != "replay":
        banners.append("FIXTURE WEB PROVIDER — search and pages are labelled local fixtures, not the live web")

    habitat = Habitat(
        settings=settings, db=db, ledger=ledger, missions=missions, memory=memory, observations=observations,
        watcher=watcher, sessions=gov.sessions, facts=gov.facts, policy=gov.policy, calls=gov.calls, kill=gov.kill,
        spend=spend, prices=default_prices(), web=web, capabilities=capabilities, labels=banners, mode=mode,
    )
    # Responsibilities are registered, not built in: the core knows nothing about any particular job.
    budget = Budget(max_turns=settings.max_turns, max_seconds=settings.mission_seconds,
                    max_cost_usd=settings.mission_budget_usd)
    for responsibility in (vault_steward.build(settings.vault_path),):
        # The operator's limits apply to every responsibility; a responsibility cannot grant itself a bigger budget.
        responsibility = dataclasses.replace(
            responsibility, grant=responsibility.grant.model_copy(update={"budget": budget}))
        missions.register(responsibility)
        habitat.responsibilities.append(responsibility)
    return habitat


def create_app(habitat: Habitat, *, supervisor: Supervisor | None = None,
               trace: Callable[[], list[dict[str, Any]]] | None = None) -> Starlette:
    surface = create_surface(habitat)

    async def kill(reason: str | None = None) -> dict[str, Any]:
        report = await habitat.kill.trigger(reason=reason or "kill switch pressed in the console", actor="owner")
        return report.model_dump(mode="json")

    routes = [
        *create_gateway_routes(settings=habitat.settings, sessions=habitat.sessions, missions=habitat.missions,
                               spend=habitat.spend, prices=habitat.prices, calls=habitat.calls, ledger=habitat.ledger),
        *create_console_routes(ledger=habitat.ledger, state=habitat.state, kill=kill,
                               reset=lambda: habitat.kill.reset(actor="owner"), trace=trace),
        Mount("/", app=surface.streamable_http_app()),          # serves /mcp
    ]

    @contextlib.asynccontextmanager
    async def lifespan(app: Starlette):
        async with surface.session_manager.run():
            task = asyncio.create_task(supervisor.run_forever()) if supervisor else None
            try:
                yield
            finally:
                if supervisor and task:
                    supervisor.stop()
                    task.cancel()
                    with contextlib.suppress(asyncio.CancelledError, Exception):
                        await task

    app = Starlette(routes=routes, lifespan=lifespan)
    app.state.habitat = habitat
    return app
