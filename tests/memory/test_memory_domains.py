"""Memory v2: domain, occurred_at, migration, time/domain queries, events, orientation relevance."""
from datetime import datetime, timedelta, timezone

import pytest

from habitat.contracts import Grant, K, MemoryRecord, Mission
from habitat.ledger import open_ledger
from habitat.memory import create_memory
from habitat.store import Database

T0 = datetime(2026, 11, 1, tzinfo=timezone.utc)


def rec(id, *, kind="self_report", domain="general", subject="topic", statement="", tags=(), status="active",
        day=None, minutes=0, source="owner"):
    t = T0 + timedelta(minutes=minutes)
    return MemoryRecord(
        id=id, kind=kind, domain=domain, subject=subject, statement=statement, source=source, tags=list(tags),
        status=status, valid_from=t, created_at=t,
        occurred_at=(T0 + timedelta(days=day)) if day is not None else None,
    )


@pytest.fixture
def env():
    db = Database()
    ledger = open_ledger(db)
    return create_memory(db, ledger, now=lambda: T0 + timedelta(days=40)), ledger


def mission(objective="Reply to the owner", query_text=""):
    return Mission(id="mis_1", responsibility="companion", objective=objective, grant=Grant(capabilities=[]),
                   context={"query_text": query_text} if query_text else {})


def test_migration_adds_columns_to_old_database():
    db = Database()
    db.script("""
    CREATE TABLE memory_records (
        id TEXT PRIMARY KEY, kind TEXT NOT NULL, subject TEXT NOT NULL, statement TEXT NOT NULL,
        source TEXT NOT NULL, evidence_refs TEXT NOT NULL, confidence REAL, status TEXT NOT NULL,
        tags TEXT NOT NULL, valid_from TEXT NOT NULL, valid_to TEXT, superseded_by TEXT, created_at TEXT NOT NULL);
    """)
    db.execute(
        "INSERT INTO memory_records VALUES ('old1','self_report','s','legacy','owner','[]',NULL,'active','[]',?,NULL,NULL,?)",
        (T0.isoformat(), T0.isoformat()),
    )
    mem = create_memory(db, open_ledger(db))
    cols = {r["name"] for r in db.query("PRAGMA table_info(memory_records)")}
    assert {"domain", "occurred_at"} <= cols
    old = mem.get("old1")
    assert old.domain == "general" and old.occurred_at is None and old.statement == "legacy"
    mem.add(rec("new1", domain="sleep", day=3))
    assert mem.get("new1").domain == "sleep"
    assert mem.get("new1").occurred_at == T0 + timedelta(days=3)
    create_memory(db, open_ledger(db))  # re-opening is a no-op


def test_query_domains_since_until_newest_first(env):
    mem, _ = env
    mem.add(rec("a", domain="sleep", kind="observation", day=1))
    mem.add(rec("b", domain="sleep", kind="observation", day=5, minutes=1))
    mem.add(rec("c", domain="journal", day=3, minutes=2))
    mem.add(rec("d", domain="sleep", kind="observation", minutes=3))  # no occurred_at: falls back to valid_from
    assert [r.id for r in mem.query(domains=["sleep"])] == ["b", "a", "d"]
    assert [r.id for r in mem.query(domains=["sleep", "journal"], since=T0 + timedelta(days=2))] == ["b", "c"]
    assert [r.id for r in mem.query(until=T0 + timedelta(days=2))] == ["a", "d"]
    assert [r.id for r in mem.query(since=T0 + timedelta(days=2), until=T0 + timedelta(days=4))] == ["c"]
    assert mem.query(domains=[]) == []
    assert [r.id for r in mem.query()] == ["a", "b", "c", "d"]  # unfiltered order unchanged


def test_add_and_revise_emit_events(env):
    mem, ledger = env
    mem.add(rec("x", domain="belief", source="owner"))
    mem.add(rec("y", domain="sleep", kind="observation", source="export.csv"))
    added = ledger.read(kinds=[K.MEMORY_ADDED])
    assert added[0].data == {"record_id": "x", "kind": "self_report", "domain": "belief", "source": "owner"}
    assert added[0].actor == "owner" and added[1].actor == "habitat"
    mem.revise("x", status="retracted")
    ev = ledger.read(kinds=[K.MEMORY_REVISED])[0]
    assert ev.data == {"record_id": "x", "status": "retracted"} and ev.actor == "owner"


def test_domains_summary(env):
    mem, _ = env
    mem.add(rec("a", domain="sleep", kind="observation", day=1))
    mem.add(rec("b", domain="sleep", kind="observation", day=4))
    mem.add(rec("c", domain="sleep", kind="interpretation", status="proposed", day=2))
    mem.add(rec("d", domain="dream", status="retracted", day=9))
    out = mem.domains()
    assert out == [{"domain": "sleep", "count": 3, "proposed": 1, "latest": (T0 + timedelta(days=4)).isoformat()}]


def test_orientation_uses_query_text_caps_observations_and_excludes_proposed(env):
    mem, ledger = env
    for d in range(10):
        mem.add(rec(f"s{d}", kind="observation", domain="sleep", subject=f"sleep_hours:{d}",
                    statement=f"Sleep on day {d}: 6 hours.", day=d, minutes=d))
    mem.add(rec("j1", domain="journal", subject="journal:x", statement="Slept badly, the deadline again.", day=8))
    mem.add(rec("p1", kind="interpretation", domain="sleep", subject="hypothesis", statement="sleep caffeine",
                status="proposed", day=9))
    mem.add(rec("r1", domain="sleep", subject="sleep", statement="sleep sleep", status="retracted", day=9))
    got = mem.orientation(mission(query_text="How has my sleep been?"), None, session_id="ses_1")
    ids = [r.id for r in got]
    obs = [r for r in got if r.kind == "observation"]
    assert [r.id for r in obs] == ["s9", "s8"]  # at most 2 per domain, most recent first
    assert "p1" not in ids and "r1" not in ids
    assert ledger.read(kinds=[K.MEMORY_SERVED])[-1].data == {"record_ids": ids}
    # without the query text nothing about sleep is relevant
    assert mem.orientation(mission(), None, session_id="ses_1") == []


def test_orientation_recency_tie_break(env):
    mem, _ = env
    mem.add(rec("old", subject="swim", statement="Thursday swim", day=1))
    mem.add(rec("new", subject="swim", statement="Thursday swim", day=5, minutes=1))
    mem.add(rec("undated", subject="swim", statement="Thursday swim", minutes=2))
    got = mem.orientation(mission(query_text="swim on thursday"), None, session_id="s")
    assert [r.id for r in got] == ["new", "old", "undated"]
