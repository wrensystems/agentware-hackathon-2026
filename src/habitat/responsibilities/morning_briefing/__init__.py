"""Morning Briefing: once a day, unprompted, an inhabitant looks across the day ahead and tells the owner what
matters. Read-only: it is granted looking tools and ``say``, and changes nothing in the world.

``build()`` returns the ``Responsibility``; work comes from ``detect`` (a daily schedule), never from the inbox.
"""
from __future__ import annotations

from habitat.contracts import Budget, Grant, Observation, Responsibility

from .brief import BRIEF
from .detect import detect
from .verify import CHECK_NAMES, verify

NAME = "morning_briefing"
DESCRIPTION = (
    "Each morning, looks across the owner's calendar, tasks, recent habitat activity and their own records, and "
    "tells them the two or three things that matter today. Changes nothing."
)

CAPABILITIES: tuple[str, ...] = (
    "orient", "say", "memory_search", "memory_get", "life_timeline",
    "calendar_list", "task_list", "home_state", "checkpoint", "report",
)

__all__ = ["BRIEF", "CAPABILITIES", "CHECK_NAMES", "NAME", "build", "detect", "verify"]


def _accepts(observation: Observation) -> bool:
    return False


def _objective(observation: Observation) -> str:
    return "Give the owner this morning's briefing."


def build() -> Responsibility:
    grant = Grant(
        capabilities=list(CAPABILITIES),
        web_search=False,
        web_fetch=False,
        budget=Budget(max_turns=16, max_seconds=180, max_cost_usd=0.30, max_attempts=2),
    )
    return Responsibility(
        name=NAME,
        description=DESCRIPTION,
        brief=BRIEF,
        grant=grant,
        accepts=_accepts,
        objective=_objective,
        verify=verify,
        tags=("schedule", "briefing"),
        detect=detect,
    )
