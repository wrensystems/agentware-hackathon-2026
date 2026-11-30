"""Kill switch: one action stops everything, in a fixed order, and stays engaged across restarts.

Order: engage -> revoke every session -> cancel in-flight calls -> terminate inhabitant processes ->
release missions -> record. Each step is isolated so a failing step cannot prevent the ones after it.
It does not undo effects that already landed.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Awaitable, Callable

from habitat.contracts.events import K, Ledger
from habitat.contracts.governance import KillReport, SessionRegistry
from habitat.contracts.missions import MissionService

from ._killstate import KillState
from .calls import TaskCallRegistry

log = logging.getLogger(__name__)

HOOK_TIMEOUT_SECONDS = 10.0


class HabitatKillSwitch:
    def __init__(
        self,
        *,
        state: KillState,
        sessions: SessionRegistry,
        calls: TaskCallRegistry,
        missions: MissionService,
        ledger: Ledger,
    ):
        self._state = state
        self._sessions = sessions
        self._calls = calls
        self._missions = missions
        self._ledger = ledger
        self._hooks: list[Callable[[], Awaitable[list[int]]]] = []
        self._lock: asyncio.Lock | None = None
        self._stopping = 0

    def engaged(self) -> bool:
        return self._state.engaged()

    def stopping(self) -> bool:
        """True while a trigger is in progress (between engaging and recording completion)."""
        return self._stopping > 0

    def on_terminate(self, hook: Callable[[], Awaitable[list[int]]]) -> None:
        self._hooks.append(hook)

    async def trigger(self, *, reason: str, actor: str = "owner") -> KillReport:
        if self._lock is None:
            self._lock = asyncio.Lock()
        self._stopping += 1
        try:
            async with self._lock:
                return await self._trigger(reason, actor)
        finally:
            self._stopping -= 1

    async def _trigger(self, reason: str, actor: str) -> KillReport:
        started = time.monotonic()
        report = KillReport(reason=reason)
        # (1) engage first so nothing new can start
        try:
            self._state.set(True, reason)
        except Exception:
            log.exception("kill: persisting the engaged flag failed (engaged in memory)")
        self._step("record trigger", lambda: self._ledger.append(K.KILL_TRIGGERED, actor=actor, data={"reason": reason}))

        # (2) revoke every session, remembering which missions they held
        held: dict[str, str] = {}
        try:
            for s in self._sessions.active():
                held[s.id] = s.mission_id
        except Exception:
            log.exception("kill: listing sessions failed")
        try:
            report.sessions_revoked = self._sessions.revoke_all(reason=f"kill switch: {reason}")
        except Exception:
            log.exception("kill: revoke_all failed; revoking one by one")
            for sid in held:
                if self._step("revoke", lambda sid=sid: self._sessions.revoke(sid, reason=f"kill switch: {reason}")):
                    report.sessions_revoked.append(sid)

        # (3) cancel in-flight calls
        try:
            report.calls_cancelled = await self._calls.cancel_all()
        except Exception:
            log.exception("kill: cancelling calls failed")

        # (4) terminate inhabitant processes
        for hook in list(self._hooks):
            try:
                pids = await asyncio.wait_for(hook(), timeout=HOOK_TIMEOUT_SECONDS)
                report.processes_terminated.extend(int(p) for p in (pids or []))
            except Exception:
                log.exception("kill: a terminate hook failed")

        # (5) release the missions the revoked sessions held
        for sid in report.sessions_revoked:
            mission_id = held.get(sid)
            if mission_id is None:
                try:
                    mission_id = self._sessions.get(sid).mission_id
                except Exception:
                    continue
            if mission_id in report.missions_released:
                continue
            if self._step("release", lambda m=mission_id: self._missions.release(m, reason="kill switch")):
                report.missions_released.append(mission_id)

        # (6) record
        report.duration_ms = int((time.monotonic() - started) * 1000)
        self._step(
            "record completion",
            lambda: self._ledger.append(K.KILL_COMPLETED, actor=actor, data=report.model_dump(mode="json")),
        )
        return report

    def reset(self, *, actor: str = "owner") -> None:
        self._state.set(False, None)
        self._ledger.append(K.KILL_RESET, actor=actor, data={})

    @staticmethod
    def _step(name: str, fn: Callable[[], object]) -> bool:
        try:
            fn()
            return True
        except Exception:
            log.exception("kill: step %s failed", name)
            return False
