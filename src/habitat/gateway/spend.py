"""Machine-global spend ledger: one SQLite file, shared by every process and checkout on the machine.

It deliberately lives outside the habitat database so the spending ceiling survives database resets. Every
operation opens its own connection; ``reserve`` and ``settle`` run inside ``BEGIN IMMEDIATE`` so the check and
the insert are one atomic step across threads and processes.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from habitat.contracts import BudgetExceeded, NotFound, new_id, utcnow

EPSILON = 1e-9
_BUSY_TIMEOUT_MS = 10_000

_SCHEMA = """
CREATE TABLE IF NOT EXISTS reservations (
    id           TEXT PRIMARY KEY,
    mission_id   TEXT NOT NULL,
    session_id   TEXT NOT NULL,
    reserved_usd REAL NOT NULL,
    state        TEXT NOT NULL CHECK (state IN ('open', 'settled')),
    charged_usd  REAL,
    created_at   TEXT NOT NULL,
    settled_at   TEXT
);
CREATE INDEX IF NOT EXISTS reservations_mission ON reservations (mission_id);
"""

# Settled rows count their charge; open rows count their full reservation.
_AMOUNT = "COALESCE(SUM(CASE WHEN state = 'open' THEN reserved_usd ELSE charged_usd END), 0.0)"


class SqliteSpendLedger:
    """``SpendLedger`` backed by its own SQLite file."""

    def __init__(self, path: Path, *, ceiling_usd: float):
        self._path = Path(path)
        self._ceiling = float(ceiling_usd)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        conn = self._connect()
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(_SCHEMA)
        finally:
            conn.close()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path, timeout=_BUSY_TIMEOUT_MS / 1000, isolation_level=None)
        conn.execute(f"PRAGMA busy_timeout={_BUSY_TIMEOUT_MS}")
        return conn

    def reserve(self, *, mission_id: str, session_id: str, amount_usd: float, mission_cap_usd: float) -> str:
        amount = float(amount_usd)
        if amount < 0:
            raise ValueError("reservation amount must be non-negative")
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                mission_total = conn.execute(
                    f"SELECT {_AMOUNT} FROM reservations WHERE mission_id = ?", (mission_id,)
                ).fetchone()[0]
                if mission_total + amount > mission_cap_usd + EPSILON:
                    raise BudgetExceeded(
                        "mission", f"spent {mission_total:.6f} + {amount:.6f} > cap {mission_cap_usd:.6f} USD"
                    )
                global_total = conn.execute(f"SELECT {_AMOUNT} FROM reservations").fetchone()[0]
                if global_total + amount > self._ceiling + EPSILON:
                    raise BudgetExceeded(
                        "global", f"spent {global_total:.6f} + {amount:.6f} > ceiling {self._ceiling:.6f} USD"
                    )
                rid = new_id("rsv")
                conn.execute(
                    "INSERT INTO reservations (id, mission_id, session_id, reserved_usd, state, created_at) "
                    "VALUES (?, ?, ?, ?, 'open', ?)",
                    (rid, mission_id, session_id, amount, utcnow().isoformat()),
                )
                conn.execute("COMMIT")
                return rid
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        finally:
            conn.close()

    def settle(self, reservation_id: str, *, actual_usd: float | None) -> float:
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute(
                    "SELECT reserved_usd, state, charged_usd FROM reservations WHERE id = ?", (reservation_id,)
                ).fetchone()
                if row is None:
                    raise NotFound(f"no reservation {reservation_id}")
                reserved, state, charged = row
                if state == "settled":
                    conn.execute("COMMIT")
                    return float(charged)
                # Unknown outcome keeps the full reservation; a larger actual is recorded truthfully.
                charge = float(reserved) if actual_usd is None else max(0.0, float(actual_usd))
                conn.execute(
                    "UPDATE reservations SET state = 'settled', charged_usd = ?, settled_at = ? WHERE id = ?",
                    (charge, utcnow().isoformat(), reservation_id),
                )
                conn.execute("COMMIT")
                return charge
            except BaseException:
                conn.execute("ROLLBACK")
                raise
        finally:
            conn.close()

    def spent(self, *, mission_id: str | None = None) -> float:
        conn = self._connect()
        try:
            if mission_id is None:
                return float(conn.execute(f"SELECT {_AMOUNT} FROM reservations").fetchone()[0])
            return float(
                conn.execute(f"SELECT {_AMOUNT} FROM reservations WHERE mission_id = ?", (mission_id,)).fetchone()[0]
            )
        finally:
            conn.close()

    def ceiling(self) -> float:
        return self._ceiling

    def remaining(self) -> float:
        return max(0.0, self._ceiling - self.spent())


def create_spend_ledger(path: Path, *, ceiling_usd: float) -> SqliteSpendLedger:
    return SqliteSpendLedger(path, ceiling_usd=ceiling_usd)
