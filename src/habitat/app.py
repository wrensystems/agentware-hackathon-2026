"""Composition root: build one habitat from settings, and expose it as one ASGI application.

Everything is wired here and nowhere else. Packages do not import each other; they receive what they
need. One process, one port, four faces: the inhabitant surface (MCP), the inference gateway, the
supervisor loop, and the owner's console.
"""
from __future__ import annotations

import asyncio
import contextlib
import dataclasses
from datetime import datetime
from typing import Any, Callable
from urllib.parse import urlsplit

from starlette.applications import Starlette
from starlette.routing import Mount

from .api import create_api_routes
from .approvals import ApprovalStore
from .capabilities import build_capabilities
from .config import Settings
from .conversation import create_conversations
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
from .organs.calendar import create_calendar
from .organs.home import create_home
from .organs.tasks import create_tasks
from .responsibilities import companion, morning_briefing, vault_steward, wellbeing_checkin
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
        conversations=create_conversations(db, ledger), approvals=ApprovalStore(db, ledger),
    )
    profile = habitat._flag_get("owner_profile", "")
    habitat.owner = {"name": OWNER_NAMES.get(profile, "the owner"), "profile": profile or None, "synthetic": True,
                     "note": "A fictional person. Everything about them in this habitat is synthetic sample data."}

    # Organs: territories of the owner's world. Each brings state, capabilities with their own rules, and an
    # honest "simulated" flag. Attaching one changes nothing in the kernel, the surface or the policy engine.
    for organ in _organs(db, ledger, memory):
        habitat.attach(organ)
    if any(o.simulated for o in habitat.organs.values()) and mode != "replay":
        habitat.labels.append("SIMULATED HOME — the home is a stateful simulation; no real devices are connected")

    # Responsibilities are registered, not built in: the core knows nothing about any particular job.
    operator = Budget(max_turns=settings.max_turns, max_seconds=settings.mission_seconds,
                      max_cost_usd=settings.mission_budget_usd)
    for responsibility in (vault_steward.build(settings.vault_path), companion.build(), morning_briefing.build(),
                           wellbeing_checkin.build()):
        # The operator's limits bound every responsibility; a responsibility cannot grant itself a bigger budget.
        own = responsibility.grant.budget
        budget = Budget(max_turns=min(own.max_turns, operator.max_turns), max_seconds=min(own.max_seconds, operator.max_seconds),
                        max_cost_usd=min(own.max_cost_usd, operator.max_cost_usd), max_attempts=own.max_attempts)
        # A grant can only name tools that exist in this habitat (an organ may be absent).
        tools = [t for t in responsibility.grant.capabilities if habitat.tool_spec(t) is not None]
        limits = dict(responsibility.grant.limits)
        if responsibility.name == "vault_steward" and "life" not in limits:
            # Filing an untrusted source needs the owner's working context, not their journal or their sleep:
            # the steward reads hostile documents and may search the web, so it is shown less of the person.
            limits["life"] = {"domains": ["work", "preference", "belief", "general"]}
        responsibility = dataclasses.replace(
            responsibility, grant=responsibility.grant.model_copy(
                update={"budget": budget, "capabilities": tools, "limits": limits}))
        missions.register(responsibility)
        habitat.responsibilities.append(responsibility)
    return habitat


OWNER_NAMES = {"researcher": "Odile Pemberthy", "operator": "the bakery owner"}


def _organs(db: Database, ledger: Any, memory: Any) -> list[Any]:
    organs: list[Any] = []
    try:
        from .life import create_life

        organs.append(create_life(db, ledger, memory, now=lambda: datetime.now().astimezone()))
    except ImportError:                                           # the life organ is optional
        pass
    local_now = lambda: datetime.now().astimezone()              # noqa: E731 - the owner's local clock
    organs += [create_calendar(db, ledger, now=local_now), create_tasks(db, ledger, now=local_now),
               create_home(db, ledger, now=local_now)]
    return organs


def seed_habitat(habitat: Habitat, *, profile: str = "researcher") -> None:
    """Fill a new habitat with the synthetic sandbox for a fictional owner: vault, owner context, and - for the
    researcher profile - a life, a calendar, tasks and a (simulated) home. Idempotent."""
    from .world import seed_world

    seed_world(habitat.settings.home, habitat.memory, profile=profile)
    habitat._flag_set("owner_profile", profile)
    habitat.owner = {**habitat.owner, "name": OWNER_NAMES.get(profile, "the owner"), "profile": profile}
    if profile == "researcher":
        for organ in habitat.organs.values():
            organ.seed(profile=profile)


_LOOPBACK = {"127.0.0.1", "localhost", "::1"}


class _OwnerOriginGuard:
    """The owner API is unauthenticated and bound to loopback, but the owner's browser also visits other sites -
    including links an inhabitant may have put in front of them. A browser always sends ``Origin`` on a
    cross-origin POST, so a state-changing ``/api/`` request whose Origin is not this habitat on a loopback name
    (or whose Host is not one, as under DNS rebinding) is refused. Clients that send no Origin (curl, tests) are
    unaffected: this closes the browser path only, it is not authentication."""

    def __init__(self, app: Any, *, hosts: set[str]):
        self._app, self._hosts = app, hosts

    def _local(self, netloc: str) -> bool:
        try:
            return (urlsplit("//" + netloc).hostname or "") in self._hosts
        except ValueError:
            return False

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope.get("type") == "http" and scope.get("method") not in ("GET", "HEAD", "OPTIONS")                 and str(scope.get("path", "")).startswith("/api/"):
            headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
            origin, host = headers.get("origin"), headers.get("host", "")
            if origin is not None:
                try:
                    o = urlsplit(origin)
                    same = o.scheme in ("http", "https") and o.netloc == host and self._local(host)
                except ValueError:
                    same = False
                if not same:
                    from starlette.responses import JSONResponse
                    await JSONResponse({"error": "cross-site request refused"}, status_code=403)(scope, receive, send)
                    return
        await self._app(scope, receive, send)


def create_app(habitat: Habitat, *, supervisor: Supervisor | None = None,
               trace: Callable[[], list[dict[str, Any]]] | None = None) -> Starlette:
    surface = create_surface(habitat)

    async def kill(reason: str | None = None) -> dict[str, Any]:
        report = await habitat.kill.trigger(reason=reason or "kill switch pressed in the console", actor="owner")
        return report.model_dump(mode="json")

    routes = [
        *create_gateway_routes(settings=habitat.settings, sessions=habitat.sessions, missions=habitat.missions,
                               spend=habitat.spend, prices=habitat.prices, calls=habitat.calls, ledger=habitat.ledger),
        *create_api_routes(habitat),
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
    app.add_middleware(_OwnerOriginGuard, hosts=_LOOPBACK | {habitat.settings.host})
    app.state.habitat = habitat
    return app
