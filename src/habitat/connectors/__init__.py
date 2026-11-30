"""Connectors: how the habitat reaches external sources belonging to a territory of the owner's world.

Loaded as an optional extension: the composition root calls ``attach(habitat)`` while building the habitat and
``create_routes(habitat)`` when building the app. See ``habitat.contracts.connectors`` and ``docs/CONNECTORS.md``.
Everything a connector may reach is fixed by the operator's environment at start; no API argument widens it.
"""
from __future__ import annotations

import importlib
import os
from typing import Any, Mapping

from habitat.contracts import K

from ._base import planned
from ._folder import FolderConnector
from ._health import HealthImportConnector
from ._keenable import KeenableConnector
from ._weather import WeatherConnector

__all__ = ["Registry", "attach", "create_routes", "build_registry"]

_REGISTRIES: dict[int, "Registry"] = {}


class Registry:
    def __init__(self, ledger: Any):
        self._ledger = ledger
        self._items: dict[str, Any] = {}

    def add(self, connector: Any) -> None:
        if not getattr(connector, "name", None) or not callable(getattr(connector, "info", None)):
            raise ValueError("a connector needs .name, info() and act()")
        self._items[connector.name] = connector

    def names(self) -> list[str]:
        return list(self._items)

    def get(self, name: str) -> Any:
        return self._items[name]

    def list(self) -> list[dict[str, Any]]:
        out = []
        for c in self._items.values():
            try:
                out.append(c.info())
            except Exception as exc:  # one broken connector must not hide the others
                out.append({"name": c.name, "title": c.name, "territory": "unknown", "status": "error",
                            "access": "none", "summary": f"info() failed ({type(exc).__name__})", "detail": {},
                            "requires": [], "last_sync": None, "simulated": False, "actions": []})
        return out

    def act(self, name: str, action: str, args: dict[str, Any]) -> dict[str, Any]:
        """Run an action and record it in the ledger (names and counts only). Raises KeyError / ValueError."""
        connector = self._items[name]
        known = {a["name"] for a in connector.info().get("actions", [])}
        if action not in known:
            raise KeyError(action)
        try:
            result = connector.act(action, dict(args or {}))
        except (KeyError, ValueError):
            raise
        except Exception as exc:
            self._audit(name, action, {"ok": False, "error": type(exc).__name__})
            raise
        self._audit(name, action, {"ok": True, **_counts(result)})
        return result

    def _audit(self, name: str, action: str, extra: dict[str, Any]) -> None:
        self._ledger.append(K.NOTE, actor="owner", data={
            "message": f"owner ran connector action {name}/{action}", "connector": name, "action": action, **extra})


def _counts(result: Any) -> dict[str, Any]:
    """Only integers and booleans from the result reach the ledger: never content, paths or tokens."""
    if not isinstance(result, dict):
        return {}
    return {k: v for k, v in result.items() if isinstance(v, (bool, int)) and not isinstance(v, float)}


def build_registry(habitat: Any, env: Mapping[str, str] | None = None, *, weather_transport: Any = None) -> Registry:
    env = os.environ if env is None else env
    registry = Registry(habitat.ledger)
    life = getattr(habitat, "organs", {}).get("life")
    registry.add(KeenableConnector(habitat.settings))
    registry.add(FolderConnector.from_env(env, db=habitat.db, life=life))
    registry.add(HealthImportConnector(life))
    registry.add(WeatherConnector.from_env(env, db=habitat.db, transport=weather_transport))
    google = _optional("habitat.google_connect")
    if google is not None and callable(getattr(google, "connectors", None)):
        for c in google.connectors(habitat):
            registry.add(c)
    for c in planned(google=google is None):
        registry.add(c)
    return registry


def _optional(name: str) -> Any:
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as exc:
        if exc.name != name:
            raise
        return None


def attach(habitat: Any) -> None:
    registry = build_registry(habitat)
    _REGISTRIES[id(habitat)] = registry
    try:
        habitat.connectors = registry
    except Exception:
        pass


def registry_for(habitat: Any) -> Registry:
    reg = getattr(habitat, "connectors", None)
    if isinstance(reg, Registry):
        return reg
    if id(habitat) not in _REGISTRIES:
        attach(habitat)
    return _REGISTRIES[id(habitat)]


def create_routes(habitat: Any) -> list[Any]:
    from ._routes import routes
    return routes(lambda: registry_for(habitat))
