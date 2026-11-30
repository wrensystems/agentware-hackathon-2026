"""The six effect capabilities: vault search/read/write, web search/fetch, and raising tasks for the owner.

Governance has already approved a request before ``execute`` runs; every capability re-checks anything that
would be dangerous if the policy layer had a bug (path jail, create-only writes, egress address checks, URL
provenance, protected-text leaks). Expected failures return ``ok=False`` with a receipt; only cancellation
propagates, after any half-done effect has been rolled back.
"""
from __future__ import annotations

from pathlib import Path

from habitat.contracts import EFFECT_TOOLS, Capability
from habitat.contracts.events import Ledger
from habitat.contracts.governance import MissionFacts
from habitat.contracts.web import WebProvider

from ._git import VaultGit
from .vault import TaskRaise, VaultRead, VaultSearch, VaultWriteNote
from .web import WebFetch, WebSearch

__all__ = ["build_capabilities"]


def build_capabilities(
    *, vault_root: Path, web: WebProvider, facts: MissionFacts, ledger: Ledger
) -> dict[str, Capability]:
    """Return exactly the ``EFFECT_TOOLS``, keyed by tool name.

    ``ledger`` is accepted for the composition contract; capability events and receipts are recorded by the
    caller (the call path that invokes ``execute``), so capabilities do not append events themselves.
    """
    del ledger
    root = Path(vault_root)
    git = VaultGit(root)  # one instance, so both writers share one lock
    caps: list[Capability] = [
        VaultSearch(facts, root),
        VaultRead(facts, root),
        VaultWriteNote(facts, root, git),
        WebSearch(facts, web),
        WebFetch(facts, web),
        TaskRaise(facts, root, git),
    ]
    out = {c.name: c for c in caps}
    assert tuple(sorted(out)) == tuple(sorted(EFFECT_TOOLS))
    return out
