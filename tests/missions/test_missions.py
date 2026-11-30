import threading
from datetime import datetime, timedelta, timezone

import pytest

from habitat.contracts import (
    Budget,
    Check,
    Grant,
    HabitatError,
    K,
    LeaseConflict,
    MissionService,
    MissionState,
    NotFound,
    Responsibility,
    VerificationResult,
)
from habitat.ledger import open_ledger
from habitat.missions import create_missions
from habitat.store import Database


class Clock:
    def __init__(self):
        self.t = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def __call__(self):
        return self.t

    def advance(self, seconds):
        self.t += timedelta(seconds=seconds)


def make_resp(name="steward", max_attempts=3):
    return Responsibility(
        name=name,
        description="test",
        brief="do it",
        grant=Grant(capabilities=["vault.read"], budget=Budget(max_attempts=max_attempts)),
        accepts=lambda obs: True,
        objective=lambda obs: "obj",
        verify=lambda ctx: VerificationResult(passed=True),
    )


@pytest.fixture
def env():
    db = Database()
    ledger = open_ledger(db)
    clock = Clock()
    svc = create_missions(db, ledger, now=clock)
    svc.register(make_resp())
    svc.register(make_resp("once", max_attempts=1))
    return svc, ledger, clock


def kinds(ledger, mission_id):
    return [e.kind for e in ledger.read(mission_id=mission_id)]


def test_protocol_and_registry(env):
    svc, _, _ = env
    assert isinstance(svc, MissionService)
    assert svc.responsibility("steward").name == "steward"
    with pytest.raises(NotFound):
        svc.responsibility("nope")
    with pytest.raises(NotFound):
        svc.create("nope", objective="x")
    with pytest.raises(NotFound):
        svc.get("mis_missing")


def test_create_copies_grant_and_emits(env):
    svc, ledger, _ = env
    m = svc.create("steward", objective="file the note", observation_id="obs_1")
    assert m.state == MissionState.PENDING and m.attempt == 0
    assert m.grant.capabilities == ["vault.read"]
    assert svc.get(m.id) == m
    (ev,) = ledger.read(mission_id=m.id)
    assert ev.kind == K.MISSION_CREATED
    assert ev.data["responsibility"] == "steward" and ev.data["observation_id"] == "obs_1"
    assert ev.data["grant"]["capabilities"] == ["vault.read"]


def test_dedupe_returns_existing_and_emits_nothing(env):
    svc, ledger, _ = env
    a = svc.create("steward", objective="x", dedupe_key="k1")
    before = len(ledger.read())
    b = svc.create("steward", objective="different", dedupe_key="k1")
    assert b == a
    assert len(ledger.read()) == before
    assert len(svc.list()) == 1


def test_claim_race_exactly_one_wins(env):
    svc, ledger, _ = env
    m = svc.create("steward", objective="x")
    results = []
    barrier = threading.Barrier(8)

    def worker(i):
        barrier.wait()
        try:
            svc.claim(m.id, f"ses_{i}")
            results.append("won")
        except LeaseConflict:
            results.append("lost")

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count("won") == 1 and results.count("lost") == 7
    got = svc.get(m.id)
    assert got.state == MissionState.CLAIMED and got.attempt == 1
    assert kinds(ledger, m.id).count(K.MISSION_CLAIMED) == 1


def test_claim_emits_attempt_and_lease(env):
    svc, ledger, clock = env
    m = svc.create("steward", objective="x")
    c = svc.claim(m.id, "ses_a", lease_seconds=60)
    assert c.lease_session == "ses_a" and c.lease_expires == clock() + timedelta(seconds=60)
    ev = ledger.read(mission_id=m.id, kinds=[K.MISSION_CLAIMED])[0]
    assert ev.session_id == "ses_a" and ev.data["attempt"] == 1


def test_next_pending_oldest_first(env):
    svc, _, clock = env
    a = svc.create("steward", objective="a")
    clock.advance(1)
    b = svc.create("steward", objective="b")
    assert svc.next_pending().id == a.id
    svc.claim(a.id, "s")
    assert svc.next_pending().id == b.id
    svc.claim(b.id, "s2")
    assert svc.next_pending() is None


def test_lease_expiry_reclaim(env):
    svc, ledger, clock = env
    m = svc.create("steward", objective="x")
    svc.claim(m.id, "ses_dead", lease_seconds=30)
    assert svc.next_pending() is None
    clock.advance(20)
    svc.renew(m.id, "ses_dead", lease_seconds=30)
    clock.advance(20)
    assert svc.next_pending() is None  # renewed lease still valid
    clock.advance(11)
    got = svc.next_pending()
    assert got is not None and got.id == m.id and got.state == MissionState.PENDING
    assert got.lease_session is None
    rel = ledger.read(mission_id=m.id, kinds=[K.MISSION_RELEASED])
    assert rel[0].data["reason"] == "lease expired"
    with pytest.raises(LeaseConflict):
        svc.renew(m.id, "ses_dead")


def test_attempts_exhaustion_fails(env):
    svc, ledger, _ = env
    m = svc.create("steward", objective="x")
    for i in range(3):
        svc.claim(m.id, f"s{i}")
        svc.release(m.id, reason="crashed")
    got = svc.get(m.id)
    assert got.state == MissionState.FAILED and got.attempt == 3
    assert kinds(ledger, m.id).count(K.MISSION_RELEASED) == 2
    assert kinds(ledger, m.id)[-1] == K.MISSION_FAILED
    with pytest.raises(LeaseConflict):
        svc.claim(m.id, "s9")


def test_release_is_idempotent(env):
    svc, ledger, _ = env
    m = svc.create("steward", objective="x")
    assert svc.release(m.id, reason="noop").state == MissionState.PENDING  # pending: no-op
    svc.claim(m.id, "s")
    svc.release(m.id, reason="killed")
    n = len(ledger.read())
    again = svc.release(m.id, reason="killed")
    assert again.state == MissionState.PENDING and len(ledger.read()) == n


def test_non_holder_renew_report_checkpoint_conflict(env):
    svc, _, _ = env
    m = svc.create("steward", objective="x")
    with pytest.raises(LeaseConflict):
        svc.renew(m.id, "s")  # not claimed at all
    svc.claim(m.id, "holder")
    with pytest.raises(LeaseConflict):
        svc.renew(m.id, "intruder")
    with pytest.raises(LeaseConflict):
        svc.report(m.id, "intruder", outcome="done", summary="x")
    with pytest.raises(LeaseConflict):
        svc.checkpoint(m.id, "intruder", done=[], next_intent="x")
    svc.renew(m.id, "holder")


def test_checkpoints(env):
    svc, ledger, _ = env
    m = svc.create("steward", objective="x")
    svc.claim(m.id, "s")
    svc.checkpoint(m.id, "s", done=["read"], next_intent="write")
    cp = svc.checkpoint(m.id, "s", done=["read", "write"], next_intent="report")
    assert cp.seq == 2
    cps = svc.checkpoints(m.id)
    assert [c.seq for c in cps] == [1, 2] and cps[1].done == ["read", "write"]
    ev = ledger.read(mission_id=m.id, kinds=[K.MISSION_CHECKPOINTED])
    assert len(ev) == 2 and ev[0].data == {"done": ["read"], "next_intent": "write"}


def test_report_done_then_conclude_passed(env):
    svc, ledger, _ = env
    m = svc.create("steward", objective="x")
    svc.claim(m.id, "s")
    r = svc.report(m.id, "s", outcome="done", summary="wrote note")
    assert r.state == MissionState.REPORTED and r.outcome == "done" and r.summary == "wrote note"
    c = svc.conclude(m.id, VerificationResult(passed=True, checks=[Check(name="a", passed=True)]))
    assert c.state == MissionState.COMPLETED
    assert kinds(ledger, m.id) == [
        K.MISSION_CREATED, K.MISSION_CLAIMED, K.MISSION_REPORTED, K.MISSION_VERIFIED, K.MISSION_COMPLETED,
    ]
    ver = ledger.read(mission_id=m.id, kinds=[K.MISSION_VERIFIED])[0]
    assert ver.data["passed"] is True and ver.data["checks"][0]["name"] == "a"
    # concluding a terminal mission changes nothing
    n = len(ledger.read())
    assert svc.conclude(m.id, VerificationResult(passed=False)).state == MissionState.COMPLETED
    assert len(ledger.read()) == n


def test_conclude_failed_releases_then_fails(env):
    svc, ledger, _ = env
    m = svc.create("steward", objective="x")
    svc.claim(m.id, "s")
    svc.report(m.id, "s", outcome="done", summary="x")
    c = svc.conclude(m.id, VerificationResult(passed=False, checks=[Check(name="cites", passed=False)]))
    assert c.state == MissionState.PENDING
    assert kinds(ledger, m.id)[-2:] == [K.MISSION_VERIFIED, K.MISSION_RELEASED]
    assert "cites" in ledger.read(mission_id=m.id)[-1].data["reason"]

    m2 = svc.create("once", objective="y")
    svc.claim(m2.id, "s")
    svc.report(m2.id, "s", outcome="done", summary="x")
    c2 = svc.conclude(m2.id, VerificationResult(passed=False))
    assert c2.state == MissionState.FAILED
    assert kinds(ledger, m2.id)[-2:] == [K.MISSION_VERIFIED, K.MISSION_FAILED]


def test_conclude_requires_reported(env):
    svc, _, _ = env
    m = svc.create("steward", objective="x")
    with pytest.raises(HabitatError):
        svc.conclude(m.id, VerificationResult(passed=True))


def test_report_blocked(env):
    svc, ledger, _ = env
    m = svc.create("steward", objective="x")
    svc.claim(m.id, "s")
    r = svc.report(m.id, "s", outcome="blocked", summary="need owner")
    assert r.state == MissionState.BLOCKED
    assert kinds(ledger, m.id)[-2:] == [K.MISSION_REPORTED, K.MISSION_BLOCKED]
    assert ledger.read(mission_id=m.id)[-1].data["reason"] == "need owner"
    assert svc.release(m.id, reason="x").state == MissionState.BLOCKED  # no-op


def test_report_failed_releases_or_fails(env):
    svc, ledger, _ = env
    m = svc.create("steward", objective="x")
    svc.claim(m.id, "s")
    r = svc.report(m.id, "s", outcome="failed", summary="source unreadable")
    assert r.state == MissionState.PENDING and r.lease_session is None
    assert ledger.read(mission_id=m.id)[-1].kind == K.MISSION_RELEASED
    assert ledger.read(mission_id=m.id)[-1].data["reason"] == "source unreadable"

    m2 = svc.create("once", objective="y")
    svc.claim(m2.id, "s")
    assert svc.report(m2.id, "s", outcome="failed", summary="no").state == MissionState.FAILED


def test_list_by_state(env):
    svc, _, _ = env
    a = svc.create("steward", objective="a")
    svc.create("steward", objective="b")
    svc.claim(a.id, "s")
    assert [m.objective for m in svc.list(states=[MissionState.PENDING])] == ["b"]
    assert len(svc.list()) == 2
    assert svc.list(states=[]) == []


def test_transition_rolls_back_with_ledger(env):
    svc, ledger, _ = env
    m = svc.create("steward", objective="x")
    db = svc._db
    with pytest.raises(RuntimeError):
        with db.transaction():
            svc.claim(m.id, "s")
            raise RuntimeError("boom")
    assert svc.get(m.id).state == MissionState.PENDING
    assert kinds(ledger, m.id) == [K.MISSION_CREATED]
