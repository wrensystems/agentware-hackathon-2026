import asyncio
import json
import sqlite3
import threading

import pytest

from habitat.contracts import K, Ledger, Subscription
from habitat.ledger import open_ledger
from habitat.store import Database


@pytest.fixture
def ledger():
    return open_ledger(Database())


def test_satisfies_protocol(ledger):
    assert isinstance(ledger, Ledger)


def test_append_assigns_increasing_seq_and_roundtrips(ledger):
    a = ledger.append(K.NOTE, data={"message": "one"})
    b = ledger.append(K.MISSION_CREATED, mission_id="mis_1", session_id="ses_1", actor="owner", data={"x": [1, 2]})
    assert 0 < a.seq < b.seq
    got = ledger.read()
    assert [e.seq for e in got] == [a.seq, b.seq]
    assert got[1].mission_id == "mis_1" and got[1].session_id == "ses_1" and got[1].actor == "owner"
    assert got[1].data == {"x": [1, 2]}
    assert got[1].ts == b.ts


def test_read_filters(ledger):
    ledger.append(K.NOTE, mission_id="m1", session_id="s1")
    ledger.append(K.MISSION_CLAIMED, mission_id="m1", session_id="s2")
    ledger.append(K.MISSION_CLAIMED, mission_id="m2", session_id="s1")
    ledger.append(K.NOTE, mission_id="m2")
    assert len(ledger.read(mission_id="m1")) == 2
    assert len(ledger.read(session_id="s1")) == 2
    assert [e.mission_id for e in ledger.read(kinds=[K.MISSION_CLAIMED])] == ["m1", "m2"]
    assert len(ledger.read(after_seq=2)) == 2
    assert len(ledger.read(limit=3)) == 3
    assert ledger.read(kinds=[]) == []
    assert [e.seq for e in ledger.read(mission_id="m2", kinds=[K.NOTE])] == [4]


def test_events_cannot_be_updated_or_deleted():
    db = Database()
    ledger = open_ledger(db)
    ledger.append(K.NOTE, data={"message": "immutable"})
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        db.execute("UPDATE events SET kind = 'tampered'")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        db.execute("DELETE FROM events")
    assert ledger.read()[0].kind == K.NOTE


def test_reopen_is_idempotent(tmp_path):
    db = Database(tmp_path / "h.db")
    open_ledger(db).append(K.NOTE)
    again = open_ledger(db)
    assert len(again.read()) == 1


def test_append_is_thread_safe(ledger):
    def worker():
        for _ in range(50):
            ledger.append(K.NOTE)

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    seqs = [e.seq for e in ledger.read()]
    assert len(seqs) == 200 and seqs == sorted(set(seqs))


def test_export_jsonl(ledger, tmp_path):
    ledger.append(K.NOTE, mission_id="m1")
    ledger.append(K.NOTE, mission_id="m2")
    out = tmp_path / "x" / "events.jsonl"
    assert ledger.export_jsonl(str(out)) == 2
    lines = out.read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["mission_id"] for line in lines] == ["m1", "m2"]
    assert ledger.export_jsonl(str(out), mission_id="m2") == 1


async def _take(sub, n, timeout=2.0):
    out = []
    for _ in range(n):
        out.append(await asyncio.wait_for(sub.__anext__(), timeout))
    return out


async def test_subscribe_delivers_same_thread_appends(ledger):
    ledger.append(K.NOTE, data={"message": "before"})
    sub = ledger.subscribe()
    assert isinstance(sub, Subscription)
    ledger.append(K.NOTE, data={"message": "after"})
    got = await _take(sub, 1)
    assert got[0].data == {"message": "after"}
    sub.close()


async def test_subscribe_delivers_events_from_other_threads(ledger):
    sub = ledger.subscribe()
    t = threading.Thread(target=lambda: [ledger.append(K.NOTE, data={"i": i}) for i in range(5)])
    t.start()
    got = await _take(sub, 5)
    t.join()
    assert [e.data["i"] for e in got] == [0, 1, 2, 3, 4]
    sub.close()


async def test_replay_then_live_has_no_gap_or_duplicate(ledger):
    for i in range(5):
        ledger.append(K.NOTE, data={"i": i})
    stop = threading.Event()

    def writer():
        i = 5
        while not stop.is_set() and i < 200:
            ledger.append(K.NOTE, data={"i": i})
            i += 1

    t = threading.Thread(target=writer)
    t.start()
    sub = ledger.subscribe(after_seq=2)  # opened while another thread is appending
    t.join()
    stop.set()
    total = len(ledger.read())
    got = await _take(sub, total - 2)
    assert [e.seq for e in got] == list(range(3, total + 1))
    sub.close()


async def test_close_unregisters_and_ends_iteration(ledger):
    sub = ledger.subscribe()
    assert ledger.subscriber_count() == 1
    sub.close()
    assert ledger.subscriber_count() == 0
    ledger.append(K.NOTE)
    with pytest.raises(StopAsyncIteration):
        await asyncio.wait_for(sub.__anext__(), 1)


async def test_async_for_iteration(ledger):
    sub = ledger.subscribe(after_seq=0)
    ledger.append(K.NOTE, data={"i": 1})
    ledger.append(K.NOTE, data={"i": 2})
    seen = []
    async for e in sub:
        seen.append(e.data["i"])
        if len(seen) == 2:
            sub.close()
    assert seen == [1, 2]
