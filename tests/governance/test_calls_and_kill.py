from __future__ import annotations

import asyncio
import time

import pytest

from habitat.contracts.common import KillEngaged
from habitat.contracts.events import K
from habitat.contracts.governance import CallRecord, CallRegistry, KillSwitch
from habitat.contracts.missions import MissionState
from habitat.governance import create_governance
from habitat.store import Database

from .conftest import FakeLedger, FakeMissions


def _rec(call_id: str, session_id: str | None = "ses_1") -> CallRecord:
    return CallRecord(call_id=call_id, session_id=session_id, mission_id="mis_1", kind="capability", name="web_fetch")


async def test_run_returns_result_and_tracks(hab):
    assert isinstance(hab.gov.calls, CallRegistry)
    seen = []

    async def work():
        seen.append([r.call_id for r in hab.gov.calls.in_flight()])
        return 42

    assert await hab.gov.calls.run(_rec("c1"), work) == 42
    assert seen == [["c1"]]
    assert hab.gov.calls.in_flight() == []


async def test_run_propagates_errors(hab):
    async def work():
        raise ValueError("x")

    with pytest.raises(ValueError):
        await hab.gov.calls.run(_rec("c1"), work)
    assert hab.gov.calls.in_flight() == []


async def test_cancel_all_by_session(hab):
    calls = hab.gov.calls
    t1 = asyncio.create_task(calls.run(_rec("a", "ses_1"), lambda: asyncio.sleep(30)))
    t2 = asyncio.create_task(calls.run(_rec("b", "ses_2"), lambda: asyncio.sleep(30)))
    await asyncio.sleep(0)
    assert {r.phase for r in calls.in_flight()} == {"in_flight"}
    cancelled = await calls.cancel_all(session_id="ses_1")
    assert [r.call_id for r in cancelled] == ["a"] and cancelled[0].phase == "cancelled"
    with pytest.raises(asyncio.CancelledError):
        await t1
    assert [r.call_id for r in calls.in_flight()] == ["b"]
    await calls.cancel_all()
    with pytest.raises(asyncio.CancelledError):
        await t2


async def test_cancelling_the_caller_cancels_the_work(hab):
    finished = []

    async def work():
        try:
            await asyncio.sleep(30)
        finally:
            finished.append(True)

    t = asyncio.create_task(hab.gov.calls.run(_rec("c"), work))
    await asyncio.sleep(0.01)
    t.cancel()
    with pytest.raises(asyncio.CancelledError):
        await t
    await asyncio.sleep(0)
    assert finished == [True]
    assert hab.gov.calls.in_flight() == []


async def test_kill_sequence(hab):
    assert isinstance(hab.gov.kill, KillSwitch)
    s, m, token = hab.claimed()
    s2, m2, _ = hab.claimed()
    hook_calls = []

    async def failing_hook():
        hook_calls.append("fail")
        raise RuntimeError("supervisor broke")

    async def good_hook():
        hook_calls.append("good")
        return [4242]

    hab.gov.kill.on_terminate(failing_hook)
    hab.gov.kill.on_terminate(good_hook)

    call = asyncio.create_task(
        hab.gov.calls.run(_rec("slow", s.id), lambda: asyncio.sleep(30))
    )
    await asyncio.sleep(0)
    started = time.monotonic()
    report = await hab.gov.kill.trigger(reason="owner pressed stop")
    elapsed = time.monotonic() - started
    assert elapsed < 1.0
    with pytest.raises(asyncio.CancelledError):
        await call

    assert hab.gov.kill.engaged()
    assert sorted(report.sessions_revoked) == sorted([s.id, s2.id])
    assert [c.call_id for c in report.calls_cancelled] == ["slow"]
    assert report.calls_cancelled[0].phase == "cancelled"
    assert report.processes_terminated == [4242]
    assert hook_calls == ["fail", "good"]
    assert sorted(report.missions_released) == sorted([m.id, m2.id])
    assert all(r == "kill switch" for _, r in hab.missions.released)
    assert hab.missions.get(m.id).state == MissionState.PENDING
    assert hab.gov.sessions.active() == []

    kinds = hab.ledger.kinds()
    assert kinds.index(K.KILL_TRIGGERED) < kinds.index(K.SESSION_REVOKED) < kinds.index(K.KILL_COMPLETED)
    completed = hab.ledger.of(K.KILL_COMPLETED)[0].data
    assert completed["sessions_revoked"] and "duration_ms" in completed
    assert completed["processes_terminated"] == [4242]

    with pytest.raises(KillEngaged):
        await hab.gov.calls.run(_rec("new"), lambda: asyncio.sleep(0))
    with pytest.raises(KillEngaged):
        hab.gov.sessions.issue(mission_id="mis_x", runtime="r", model="m")
    from habitat.contracts.common import Unauthorized

    with pytest.raises(Unauthorized):
        hab.gov.sessions.authenticate(token)

    again = await hab.gov.kill.trigger(reason="twice")
    assert again.sessions_revoked == [] and again.calls_cancelled == [] and again.missions_released == []
    assert hab.gov.kill.engaged()


async def test_kill_ordering_engages_before_revoking(hab):
    s, m, _ = hab.claimed()
    observed = []

    original = hab.gov.sessions.revoke_all

    def spy(*, reason):
        observed.append(hab.gov.kill.engaged())
        return original(reason=reason)

    hab.gov.sessions.revoke_all = spy  # type: ignore[method-assign]
    await hab.gov.kill.trigger(reason="r")
    assert observed == [True]


async def test_kill_survives_failing_steps(hab):
    s, m, _ = hab.claimed()

    def broken_release(mission_id, *, reason):
        raise RuntimeError("missions down")

    hab.missions.release = broken_release  # type: ignore[method-assign]

    async def broken_cancel(*, session_id=None):
        raise RuntimeError("calls down")

    hab.gov.calls.cancel_all = broken_cancel  # type: ignore[method-assign]
    report = await hab.gov.kill.trigger(reason="r")
    assert report.sessions_revoked == [s.id]
    assert report.missions_released == []
    assert hab.ledger.of(K.KILL_COMPLETED)


async def test_reset(hab):
    await hab.gov.kill.trigger(reason="r")
    hab.gov.kill.reset(actor="owner")
    assert not hab.gov.kill.engaged()
    assert hab.ledger.of(K.KILL_RESET)
    hab.gov.sessions.issue(mission_id="mis_after", runtime="r", model="m")
    assert await hab.gov.calls.run(_rec("ok"), lambda: asyncio.sleep(0, result="done")) == "done"


async def test_engaged_state_survives_restart(tmp_path):
    path = tmp_path / "habitat.sqlite"
    db = Database(path)
    gov = create_governance(db, FakeLedger(), FakeMissions(), vault_root=tmp_path)
    await gov.kill.trigger(reason="r")
    db.close()

    db2 = Database(path)
    gov2 = create_governance(db2, FakeLedger(), FakeMissions(), vault_root=tmp_path)
    assert gov2.kill.engaged()
    with pytest.raises(KillEngaged):
        gov2.sessions.issue(mission_id="m", runtime="r", model="m")
    gov2.kill.reset()
    db2.close()

    db3 = Database(path)
    assert not create_governance(db3, FakeLedger(), FakeMissions(), vault_root=tmp_path).kill.engaged()
    db3.close()
