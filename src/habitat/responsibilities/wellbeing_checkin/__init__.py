"""Wellbeing Check-in: when deterministic signals in the owner's own records suggest something is off, an
inhabitant looks carefully and raises it, gently, with the evidence. Not a diagnosis.

``build()`` returns the ``Responsibility``; work comes from ``detect`` (signals computed by the life organ).
"""
from __future__ import annotations

from habitat.contracts import Budget, Grant, Observation, Responsibility

from .brief import BRIEF
from .detect import detect
from .verify import CHECK_NAMES, verify

NAME = "wellbeing_checkin"
DESCRIPTION = (
    "When the owner's own records show a signal worth a look (several short nights, for example), checks it "
    "against a wider window and their own words, then raises it gently with the evidence and offers one or two "
    "small things. Not a diagnosis."
)

CAPABILITIES: tuple[str, ...] = (
    "orient", "say", "remember", "relate", "memory_search", "memory_get", "life_timeline",
    "calendar_list", "calendar_add", "task_list", "task_add", "home_state", "home_set",
    "checkpoint", "report",
)

LIMITS = {
    "home": {"devices": ["study_lamp", "bedroom_lamp", "study_blind", "bedroom_blind"], "max_changes": 3},
    "calendar": {"horizon_days": 7, "max_adds": 1},
    "tasks": {"max_adds": 1},
}

__all__ = ["BRIEF", "CAPABILITIES", "CHECK_NAMES", "NAME", "build", "detect", "verify"]


def _accepts(observation: Observation) -> bool:
    return False


def _objective(observation: Observation) -> str:
    return "Look into a signal in the owner's own records and check in with them."


def build() -> Responsibility:
    grant = Grant(
        capabilities=list(CAPABILITIES),
        web_search=False,
        web_fetch=False,
        limits={k: dict(v) for k, v in LIMITS.items()},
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
        tags=("signal", "wellbeing"),
        detect=detect,
    )
