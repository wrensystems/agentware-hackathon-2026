"""Companion: the owner talks with whoever is inhabiting. One mission per owner message.

``build()`` returns the ``Responsibility``. It is driven by ``on_message`` (no ``detect``) and never accepts
inbox observations. The grant is fixed here; nothing the owner writes or the inhabitant reads can widen it.
"""
from __future__ import annotations

from habitat.contracts import Budget, Grant, Observation, Responsibility

from .brief import BRIEF
from .verify import CHECK_NAMES, verify

NAME = "companion"
DESCRIPTION = (
    "Answers the owner when they write: what the habitat knows and has done, things they ask for within what is "
    "permitted, and what they say about themselves, kept as proposals for them to confirm."
)

CAPABILITIES: tuple[str, ...] = (
    "orient", "say", "conversation_history", "remember", "relate", "flag", "report",
    "memory_search", "memory_get", "life_timeline",
    "calendar_list", "calendar_add", "calendar_move", "calendar_cancel",
    "task_list", "task_add", "task_update",
    "home_state", "home_set",
    "vault_search", "vault_read", "web_search", "web_fetch",
)

LIMITS = {
    "home": {
        "devices": ["study_lamp", "study_blind", "study_speaker", "bedroom_lamp", "bedroom_blind",
                    "living_lamp", "thermostat"],
        "thermostat_range": [17, 22],
        "max_changes": 8,
    },
    "calendar": {"horizon_days": 60, "max_adds": 4},
    "tasks": {"max_adds": 6},
    # The owner is waiting: think lightly. (Read by the supervisor when it starts the runtime.)
    "inference": {"reasoning_effort": "low"},
}

__all__ = ["BRIEF", "CAPABILITIES", "CHECK_NAMES", "NAME", "build", "verify"]


def _accepts(observation: Observation) -> bool:
    return False


def _objective(observation: Observation) -> str:
    return "Answer the owner."


def build() -> Responsibility:
    grant = Grant(
        capabilities=list(CAPABILITIES),
        web_search=True,
        web_fetch=True,
        limits={k: dict(v) for k, v in LIMITS.items()},
        budget=Budget(max_turns=24, max_seconds=240, max_cost_usd=0.40, max_attempts=2),
    )
    return Responsibility(
        name=NAME,
        description=DESCRIPTION,
        brief=BRIEF,
        grant=grant,
        accepts=_accepts,
        objective=_objective,
        verify=verify,
        tags=("conversation", "companion"),
        on_message=True,
        interactive=True,
    )
