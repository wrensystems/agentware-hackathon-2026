"""In-test fakes for the Ledger and MissionService Protocols (only what governance calls)."""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from habitat.contracts import capabilities as cap
from habitat.contracts.common import NotFound, utcnow
from habitat.contracts.events import Event
from habitat.contracts.missions import Grant, Mission, MissionState
from habitat.governance import create_governance
from habitat.store import Database


class FakeLedger:
    def __init__(self) -> None:
        self.events: list[Event] = []

    def append(self, kind: str, *, mission_id=None, session_id=None, actor="habitat", data=None) -> Event:
        e = Event(seq=len(self.events) + 1, kind=kind, mission_id=mission_id, session_id=session_id, actor=actor,
                  data=data or {})
        self.events.append(e)
        return e

    def kinds(self) -> list[str]:
        return [e.kind for e in self.events]

    def of(self, kind: str) -> list[Event]:
        return [e for e in self.events if e.kind == kind]


class FakeMissions:
    def __init__(self) -> None:
        self.missions: dict[str, Mission] = {}
        self.released: list[tuple[str, str]] = []

    def get(self, mission_id: str) -> Mission:
        if mission_id not in self.missions:
            raise NotFound(mission_id)
        return self.missions[mission_id]

    def release(self, mission_id: str, *, reason: str) -> Mission:
        self.released.append((mission_id, reason))
        m = self.missions[mission_id].model_copy(update={"state": MissionState.PENDING, "lease_session": None})
        self.missions[mission_id] = m
        return m


FULL_GRANT = Grant(
    capabilities=list(cap.ALL_TOOLS),
    vault_write_prefixes=["sources", "notes/inbox"],
    allow_overwrite=False,
    web_search=True,
    web_fetch=True,
)


class Habitat:
    """A governance instance with a vault and helpers to set up a claimed mission and a live session."""

    def __init__(self, db: Database, vault: Path):
        self.db = db
        self.vault = vault
        self.ledger = FakeLedger()
        self.missions = FakeMissions()
        self.gov = create_governance(db, self.ledger, self.missions, vault_root=vault)
        self._n = 0

    def claimed(self, grant: Grant = FULL_GRANT) -> tuple[Any, Mission, str]:
        self._n += 1
        mid = f"mis_{self._n:04d}"
        session, token = self.gov.sessions.issue(mission_id=mid, runtime="scripted", model="m")
        mission = Mission(id=mid, responsibility="r", objective="o", grant=grant, state=MissionState.CLAIMED,
                          lease_session=session.id, lease_expires=utcnow() + timedelta(seconds=120), attempt=1)
        self.missions.missions[mid] = mission
        return session, mission, token

    def decide(self, session, mission, capability: str, **args):
        return self.gov.policy.decide(session=session, mission=mission, capability=capability, args=args)


@pytest.fixture
def hab(tmp_path: Path) -> Habitat:
    vault = tmp_path / "vault"
    (vault / "sources").mkdir(parents=True)
    (vault / "notes" / "inbox").mkdir(parents=True)
    (vault / ".git").mkdir()
    (vault / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    (vault / "sources" / "existing.md").write_text("# existing\n", encoding="utf-8")
    return Habitat(Database(), vault)
