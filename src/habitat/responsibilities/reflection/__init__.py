"""Reflection: when the owner's recent records hold both what they wrote and what was measured, an inhabitant
looks across their life domains and proposes, at most, two evidence-linked connections for them to accept or
reject. Not a diagnosis; changes nothing in the world.

``build()`` returns the ``Responsibility``; work comes from ``detect`` (at most one per local day).
"""
from __future__ import annotations

from habitat.contracts import Budget, Grant, Observation, Responsibility

from .brief import BRIEF
from .detect import detect
from .verify import CHECK_NAMES, verify

NAME = "reflection"
DESCRIPTION = (
    "Looks across what the owner wrote (journal, dreams, reflections, stated beliefs) and what their records "
    "show (sleep, physiology, activity, calendar, tasks), proposes at most two evidence-linked connections for "
    "them to accept or reject, and asks for their own reading. Changes nothing."
)

CAPABILITIES: tuple[str, ...] = (
    "orient", "memory_search", "memory_get", "life_timeline", "calendar_list", "task_list",
    "conversation_history", "relate", "say", "checkpoint", "report",
)

__all__ = ["BRIEF", "CAPABILITIES", "CHECK_NAMES", "NAME", "build", "detect", "verify"]


def _accepts(observation: Observation) -> bool:
    return False


def _objective(observation: Observation) -> str:
    return "Look across the owner's life domains and propose connections worth raising, if any."


def build() -> Responsibility:
    grant = Grant(
        capabilities=list(CAPABILITIES),
        web_search=False,
        web_fetch=False,
        limits={},
        budget=Budget(max_turns=20, max_seconds=240, max_cost_usd=0.40, max_attempts=2),
    )
    return Responsibility(
        name=NAME,
        description=DESCRIPTION,
        brief=BRIEF,
        grant=grant,
        accepts=_accepts,
        objective=_objective,
        verify=verify,
        tags=("reflection", "proactive"),
        detect=detect,
    )
