"""Shared helpers for building connector ``info()`` dicts."""
from __future__ import annotations

from typing import Any

from habitat.contracts.connectors import ConnectionStatus


def arg(name: str, label: str, type: str = "string", required: bool = True) -> dict[str, Any]:
    return {"name": name, "label": label, "type": type, "required": required}


def action(name: str, label: str, args: list[dict[str, Any]] | None = None, destructive: bool = False) -> dict[str, Any]:
    return {"name": name, "label": label, "args": list(args or []), "destructive": destructive}


def info(*, name: str, title: str, territory: str, status: ConnectionStatus | str, access: str, summary: str,
         detail: dict[str, Any] | None = None, requires: list[str] | None = None, last_sync: str | None = None,
         simulated: bool = False, actions: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "name": name, "title": title, "territory": territory,
        "status": status.value if isinstance(status, ConnectionStatus) else str(status),
        "access": access, "summary": summary, "detail": dict(detail or {}), "requires": list(requires or []),
        "last_sync": last_sync, "simulated": bool(simulated), "actions": list(actions or []),
    }


class Planned:
    """A connector that is described but not built. It has no actions."""

    def __init__(self, name: str, title: str, territory: str, summary: str, requires: list[str]):
        self.name, self._title, self._territory, self._summary, self._requires = name, title, territory, summary, requires

    def info(self) -> dict[str, Any]:
        return info(name=self.name, title=self._title, territory=self._territory, status=ConnectionStatus.PLANNED,
                    access="none", summary=self._summary, requires=self._requires)

    def act(self, action: str, args: dict[str, Any]) -> dict[str, Any]:
        raise KeyError(action)


GOOGLE_REQUIRES = ["A Google Cloud OAuth client (Desktop app) with the Calendar and Tasks APIs enabled",
                   "The owner's consent in a browser"]


def planned(google: bool) -> list[Planned]:
    out = [
        Planned("home-assistant", "Home Assistant", "home",
                "Planned: the real counterpart to the simulated home. Not built; the home organ is a simulation.",
                ["A Home Assistant instance on the owner's network", "A long-lived access token chosen by the operator"]),
        Planned("activitywatch", "ActivityWatch", "digital activity",
                "Planned: read the owner's digital activity from a local ActivityWatch server. Not built.",
                ["ActivityWatch running locally", "The owner's choice of which buckets to share"]),
        Planned("external-mcp", "External MCP servers", "capabilities",
                "Planned: approved external MCP servers as governed capability providers. Rule: explicit "
                "registration, per-tool permission, argument validation and audited execution through the habitat; "
                "never a path around governance. Not built.",
                ["An operator-maintained allowlist of servers and tools", "A policy rule per tool"]),
    ]
    if google:
        out += [
            Planned("google-calendar", "Google Calendar", "calendar",
                    "Planned: read the owner's Google Calendar into the calendar organ. Not built here.", GOOGLE_REQUIRES),
            Planned("google-tasks", "Google Tasks", "tasks",
                    "Planned: read the owner's Google Tasks into the tasks organ. Not built here.", GOOGLE_REQUIRES),
        ]
    return out
