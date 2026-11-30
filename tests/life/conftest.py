from datetime import datetime, timedelta, timezone

import pytest

from habitat.ledger import open_ledger
from habitat.life import create_life
from habitat.memory import create_memory
from habitat.store import Database

NOW = datetime(2026, 11, 29, 8, 0, tzinfo=timezone.utc)


class Env:
    def __init__(self, now=NOW):
        self.now = now
        self.db = Database()
        self.ledger = open_ledger(self.db)
        self.memory = create_memory(self.db, self.ledger, now=lambda: self.now)
        self.life = create_life(self.db, self.ledger, self.memory, now=lambda: self.now)


@pytest.fixture
def env():
    return Env()


def daily_csv(columns: dict[str, list], *, end=NOW.date()) -> str:
    """Rows ending at ``end``; each column a list of values, oldest first (None -> empty cell)."""
    n = max(len(v) for v in columns.values())
    lines = ["date," + ",".join(columns)]
    for i in range(n):
        d = end - timedelta(days=n - 1 - i)
        cells = []
        for values in columns.values():
            v = values[i] if i < len(values) else None
            cells.append("" if v is None else str(v))
        lines.append(d.isoformat() + "," + ",".join(cells))
    return "\n".join(lines) + "\n"
