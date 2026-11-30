"""The ledger: an append-only SQLite event stream (see ``habitat.contracts.events``).

Public factory: ``open_ledger(db) -> Ledger``.
"""
from __future__ import annotations

from ._ledger import SqliteLedger, open_ledger

__all__ = ["SqliteLedger", "open_ledger"]
