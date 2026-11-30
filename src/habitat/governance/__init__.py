"""Governance: sessions, mission facts, policy, call tracking and the kill switch.

Design stance: an inhabitant may be fully compromised by prompt injection. Every guarantee here is code,
outside any model prompt. Knowledge is not authority; registration is not authorization.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from habitat.contracts.events import Ledger
from habitat.contracts.governance import CallRegistry, KillSwitch, MissionFacts, Policy, SessionRegistry
from habitat.contracts.missions import MissionService
from habitat.store import Database

from ._killstate import KillState
from .calls import TaskCallRegistry
from .facts import SqliteMissionFacts, normalise_url
from .kill import HabitatKillSwitch
from .policy import HabitatPolicy
from .sessions import SqliteSessionRegistry


@dataclass
class Governance:
    sessions: SessionRegistry
    facts: MissionFacts
    policy: Policy
    calls: CallRegistry
    kill: KillSwitch


def create_governance(db: Database, ledger: Ledger, missions: MissionService, *, vault_root: Path) -> Governance:
    state = KillState(db)
    sessions = SqliteSessionRegistry(db, ledger, state)
    facts = SqliteMissionFacts(db)
    calls = TaskCallRegistry(state)
    policy = HabitatPolicy(
        facts=facts, vault_root=Path(vault_root), kill_engaged=state.engaged, sessions=sessions, missions=missions
    )
    kill = HabitatKillSwitch(state=state, sessions=sessions, calls=calls, missions=missions, ledger=ledger)
    return Governance(sessions=sessions, facts=facts, policy=policy, calls=calls, kill=kill)


__all__ = ["Governance", "create_governance", "normalise_url"]
