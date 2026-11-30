"""Connectors: how the habitat reaches an external source belonging to a territory of the owner's world.

An **organ** is a territory of the person's world (calendar, tasks, home, life, vault, web): it holds state,
capabilities and owner actions. A **connector** is a way in from outside for one territory: a folder the operator
chose, an import format, a public API. Connectors never give inhabitants new tools; data a connector brings in
arrives as records through the territory's existing ingestion, and is attributed and audited there.

Security boundary: the owner API that drives connectors is local and unauthenticated, so nothing reachable through
it may widen what the habitat can reach. Which folders may be read, which coordinates are used, which keys exist,
is fixed by the operator's environment at start, never by an API argument. Connectors are read-only towards the
outside world in this version.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Protocol, runtime_checkable


class ConnectionStatus(str, Enum):
    CONNECTED = "connected"          # configured and usable now
    AVAILABLE = "available"          # can be used once the operator configures it (see ``requires``)
    EXPERIMENTAL = "experimental"    # built, but not verified against the live service
    SIMULATED = "simulated"          # stands in for a real source (offline fixtures, simulated devices)
    PLANNED = "planned"              # described, not built; has no actions
    ERROR = "error"                  # configured but failing


ACCESS = ("read", "read-write", "none")

# info() returns exactly these keys:
# {name, title, territory, status, access, summary, detail: {label: value}, requires: [str],
#  last_sync: iso | None, simulated: bool,
#  actions: [{name, label, args: [{name, label, type, required}], destructive: bool}]}
INFO_KEYS = ("name", "title", "territory", "status", "access", "summary", "detail", "requires", "last_sync",
             "simulated", "actions")


@runtime_checkable
class Connector(Protocol):
    name: str

    def info(self) -> dict[str, Any]: ...

    def act(self, action: str, args: dict[str, Any]) -> dict[str, Any]:
        """Run an owner-initiated action. Raises ``KeyError`` for an unknown action and ``ValueError`` for bad
        arguments. Returns a JSON-serialisable result (counts, names and diagnostics; never tokens)."""
        ...
