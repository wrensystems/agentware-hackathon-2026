"""Call registry: every call the habitat is holding on an inhabitant's behalf, as a cancellable task.

It records nothing in the ledger itself; the capability surface and the gateway own those events.
"""
from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable

from habitat.contracts.common import KillEngaged
from habitat.contracts.governance import CallRecord

from ._killstate import KillState

CANCEL_WAIT_SECONDS = 5.0


class TaskCallRegistry:
    def __init__(self, kill: KillState):
        self._kill = kill
        self._live: dict[str, tuple[asyncio.Task[Any], CallRecord]] = {}

    async def run(self, record: CallRecord, work: Callable[[], Awaitable[Any]]) -> Any:
        # No await between the check and the registration: kill cannot slip in between on this loop.
        if self._kill.engaged():
            raise KillEngaged("The kill switch is engaged; no call may start.")
        live = record.model_copy(update={"phase": "in_flight"})
        task: asyncio.Task[Any] = asyncio.ensure_future(work())
        key = f"{live.call_id}:{id(task)}"
        self._live[key] = (task, live)
        try:
            # If the awaiting caller is itself cancelled, awaiting the task cancels it too.
            return await task
        finally:
            self._live.pop(key, None)

    def in_flight(self) -> list[CallRecord]:
        return [rec for task, rec in self._live.values() if not task.done()]

    async def cancel_all(self, *, session_id: str | None = None) -> list[CallRecord]:
        chosen = [
            (task, rec)
            for task, rec in list(self._live.values())
            if not task.done() and (session_id is None or rec.session_id == session_id)
        ]
        for task, _ in chosen:
            task.cancel()
        if chosen:
            await asyncio.wait([t for t, _ in chosen], timeout=CANCEL_WAIT_SECONDS)
        return [rec.model_copy(update={"phase": "cancelled"}) for _, rec in chosen]
