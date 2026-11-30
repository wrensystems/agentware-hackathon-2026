"""Summon, watch, replace."""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path

from ..contracts import (
    ENV_INFERENCE_URL,
    ENV_MAX_TURNS,
    ENV_MCP_URL,
    ENV_MODEL,
    ENV_REASONING_EFFORT,
    ENV_SESSION_TOKEN,
    HabitatError,
    K,
    KillEngaged,
    LeaseConflict,
    Mission,
    MissionState,
)
from ..kernel import Habitat

# runtime name -> entry module. Each is a *different loop implementation* speaking the same two protocols.
RUNTIMES: dict[str, str] = {
    "openai-agents": "habitat.inhabitants.runtimes.openai_agents",   # OpenAI Agents SDK
    "reference": "habitat.inhabitants.runtimes.reference",           # minimal raw loop, no agent framework
    "pydantic-ai": "habitat.inhabitants.runtimes.pydantic_ai_runtime",  # PydanticAI (optional extra)
    "scripted": "habitat.inhabitants.runtimes.scripted",             # SIMULATED: deterministic, no model
}

# The only host variables a runtime process inherits. No provider key is ever among them.
_HOST_PASSTHROUGH = ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "PATH", "TEMP", "TMP", "TMPDIR",
                     "LANG", "LC_ALL", "SSL_CERT_FILE", "SSL_CERT_DIR")


def inhabitant_env(habitat: Habitat, *, token: str, model: str, effort: str | None = None) -> dict[str, str]:
    """The complete environment of an inhabitant process: an allow-list, never a copy of ours."""
    s = habitat.settings
    env = {k: os.environ[k] for k in _HOST_PASSTHROUGH if k in os.environ}
    src_root = str(Path(__file__).resolve().parents[2])           # so `-m habitat...` resolves from a source checkout
    env.update({
        "PYTHONPATH": src_root,
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUNBUFFERED": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "OPENAI_AGENTS_DISABLE_TRACING": "1",
        ENV_MCP_URL: f"{s.base_url}/mcp",
        ENV_INFERENCE_URL: f"{s.base_url}/v1",
        ENV_SESSION_TOKEN: token,
        ENV_MODEL: model,
        ENV_REASONING_EFFORT: effort or s.reasoning_effort,
        ENV_MAX_TURNS: str(s.max_turns),
    })
    return env


class Supervisor:
    def __init__(self, habitat: Habitat, *, runtimes: list[str], python: str | None = None, poll_seconds: float = 0.5,
                 max_parallel: int = 3, proactive: bool = True, detect_seconds: float = 20.0):
        unknown = [r for r in runtimes if r not in RUNTIMES]
        if unknown or not runtimes:
            raise ValueError(f"unknown runtime(s) {unknown}; known: {sorted(RUNTIMES)}")
        self.h = habitat
        self.runtimes = runtimes
        self.python = python or sys.executable
        self.poll_seconds = poll_seconds
        self.max_parallel = max(1, max_parallel)
        self.proactive = proactive                 # evaluate responsibilities' detectors in run_forever
        self.detect_seconds = detect_seconds
        self._procs: dict[str, asyncio.subprocess.Process] = {}
        self._stop = asyncio.Event()
        habitat.kill.on_terminate(self.terminate_all)

    # -------------------------------------------------------------- kill-switch hook
    async def terminate_all(self) -> list[int]:
        """Terminate every inhabitant process now. Returns the pids. (The kill switch calls this *after*
        it has revoked sessions and cancelled in-flight calls, so the processes are already powerless.)"""
        pids: list[int] = []
        for proc in list(self._procs.values()):
            if proc.returncode is None:
                pids.append(proc.pid)
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
        return pids

    # -------------------------------------------------------------- one attempt
    def _interactive(self, mission: Mission) -> bool:
        try:
            return bool(self.h.missions.responsibility(mission.responsibility).interactive)
        except HabitatError:
            return False

    def runtime_for(self, mission: Mission) -> str:
        """Which runtime to summon. Background work rotates by attempt, so a replacement is a *different*
        runtime. A conversation turn uses the owner's choice — a named runtime, or "rotate", in which case
        each turn is answered by the next runtime in the list: the conversation continues, the mind changes."""
        n = len(self.runtimes)
        if self._interactive(mission):
            choice = self.h.conversation_runtime
            if choice in self.runtimes:
                base = self.runtimes.index(choice)
            else:
                base = int(self.h._flag_get("conversation_turns", "0")) % n
            return self.runtimes[(base + mission.attempt) % n]
        return self.runtimes[mission.attempt % n]

    async def run_mission(self, mission: Mission) -> Mission:
        h = self.h
        runtime = self.runtime_for(mission)
        model = "none" if runtime == "scripted" else h.settings.model
        previous = [e.data.get("runtime") for e in h.ledger.read(mission_id=mission.id, kinds=[K.SESSION_ISSUED])]
        h.ledger.append(K.NOTE, mission_id=mission.id, data={
            "message": (f"summoning a '{runtime}' inhabitant to continue the mission from habitat state "
                        f"(attempt {mission.attempt + 1}; previous inhabitant: '{previous[-1]}')"
                        if previous else f"summoning a '{runtime}' inhabitant (attempt 1)"),
            "runtime": runtime, "attempt": mission.attempt + 1})
        try:
            session, token = h.sessions.issue(mission_id=mission.id, runtime=runtime, model=model)
        except (KillEngaged, LeaseConflict):
            return mission
        if self._interactive(mission) and mission.attempt == 0:    # one more conversation turn: advances the rotation
            h._flag_set("conversation_turns", str(int(h._flag_get("conversation_turns", "0")) + 1))
        try:
            h.missions.claim(mission.id, session.id, lease_seconds=h.settings.lease_seconds)
        except LeaseConflict:
            h.sessions.revoke(session.id, reason="lost the claim")
            return h.missions.get(mission.id)

        workdir = tempfile.mkdtemp(prefix="inhabitant-")          # empty; the runtime has nothing to find there
        proc = await asyncio.create_subprocess_exec(
            self.python, "-m", RUNTIMES[runtime],
            env=inhabitant_env(h, token=token, model=model,
                               effort=(mission.grant.limits.get("inference") or {}).get("reasoning_effort")),
            cwd=workdir,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        )
        self._procs[session.id] = proc
        note = None
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), timeout=mission.grant.budget.max_seconds)
        except asyncio.TimeoutError:
            proc.kill()
            out, _ = await proc.communicate()
            note = "time budget exceeded; process terminated"
            h.sessions.revoke(session.id, reason=note)
        finally:
            self._procs.pop(session.id, None)

        code = proc.returncode
        try:
            h.sessions.mark_exited(session.id, exit_code=code)
        except HabitatError:
            pass
        killed = h.kill.engaged()
        if code != 0 or note:
            tail = (out or b"").decode("utf-8", "replace")[-1200:].replace(token, "[session-token]")
            message = note or ("inhabitant process terminated by the kill switch (expected)" if killed
                               else "inhabitant process exited abnormally")
            data = {"message": message, "exit_code": code, "runtime": runtime}
            if not killed:
                data["output_tail"] = tail                         # after a kill the tail is just the fallout
            h.ledger.append(K.NOTE, mission_id=mission.id, session_id=session.id, data=data)
        if h.kill.engaged():
            return h.missions.get(mission.id)                      # the kill switch has already released it
        return h.settle(mission.id)

    # -------------------------------------------------------------- the loop
    async def step(self) -> Mission | None:
        """Perceive, then run at most one pending mission to its conclusion. Returns it, or None if idle."""
        if self.h.kill.engaged():
            return None
        self.h.perceive()
        mission = self.h.missions.next_pending()
        if mission is None:
            return None
        return await self.run_mission(mission)

    def _next(self, running: set[str]) -> Mission | None:
        """The next mission to summon for: the owner waiting in a conversation comes before background work."""
        self.h.missions.next_pending()                             # also reclaims expired leases
        pending = [m for m in self.h.missions.list(states=[MissionState.PENDING]) if m.id not in running]
        if not pending:
            return None
        pending.sort(key=lambda m: (not self._interactive(m), m.created_at))
        return pending[0]

    async def _guarded(self, mission: Mission) -> None:
        try:
            await self.run_mission(mission)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # one mission's failure must not take the supervisor down
            self.h.ledger.append(K.NOTE, mission_id=mission.id,
                                 data={"message": "supervisor error", "error": f"{type(exc).__name__}: {exc}"})

    async def run_forever(self) -> None:
        """The habitat's own loop: perceive, detect, and keep up to ``max_parallel`` inhabitants at work."""
        running: dict[str, asyncio.Task] = {}
        last_detect = 0.0
        loop = asyncio.get_running_loop()
        try:
            while not self._stop.is_set():
                try:
                    for mid in [m for m, t in running.items() if t.done()]:
                        running.pop(mid)
                    if not self.h.kill.engaged():
                        self.h.perceive()
                        if self.proactive and loop.time() - last_detect >= self.detect_seconds:
                            last_detect = loop.time()
                            self.h.detect()
                        while len(running) < self.max_parallel:
                            mission = self._next(set(running))
                            if mission is None:
                                break
                            running[mission.id] = asyncio.create_task(self._guarded(mission))
                except asyncio.CancelledError:
                    raise
                except Exception as exc:  # the supervisor must outlive any single failure
                    self.h.ledger.append(K.NOTE, data={"message": "supervisor error", "error": f"{type(exc).__name__}: {exc}"})
                try:
                    await asyncio.wait_for(self._stop.wait(), timeout=self.poll_seconds)
                except asyncio.TimeoutError:
                    pass
        finally:
            for task in running.values():
                task.cancel()

    async def drain(self, *, max_missions: int = 100) -> list[Mission]:
        """Run until nothing is pending. Used by one-shot commands and tests."""
        finished: list[Mission] = []
        for _ in range(max_missions):
            mission = await self.step()
            if mission is None:
                break
            finished.append(mission)
        return finished

    def stop(self) -> None:
        self._stop.set()
