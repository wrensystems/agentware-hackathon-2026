"""Vault Steward: turn an inbound source into a verified, linked, attributed note in the owner's vault, and say
what it changes for this owner.

``build(vault_root)`` returns the ``Responsibility``. The grant is fixed here, before anything untrusted is read.
"""
from __future__ import annotations

from pathlib import Path

from habitat.contracts import ALL_TOOLS, Budget, Grant, Observation, Responsibility

from .brief import BRIEF, FRONTMATTER_KEYS, NOTE_DIR, SECTIONS, TASK_DIR
from .verify import CHECK_NAMES, verify

NAME = "vault_steward"
DESCRIPTION = (
    "Turns each inbound source into one verified, linked, attributed note under sources/ in the owner's vault, "
    "and says what it changes for this owner."
)

__all__ = ["BRIEF", "CHECK_NAMES", "FRONTMATTER_KEYS", "NAME", "SECTIONS", "build", "verify"]


def _accepts(observation: Observation) -> bool:
    return True


def _objective(observation: Observation) -> str:
    name = " ".join(str(getattr(observation, "source_name", "") or "the inbound source").split())
    return f"File the inbound source '{name}' as one verified, linked note in the vault, and say what it changes for the owner."


def build(vault_root: Path) -> Responsibility:
    """The Vault Steward responsibility for the vault at ``vault_root`` (used by the verifier via VerifyContext)."""
    grant = Grant(
        capabilities=list(ALL_TOOLS),
        vault_write_prefixes=[NOTE_DIR, TASK_DIR],
        allow_overwrite=False,
        web_search=True,
        web_fetch=True,
        budget=Budget(),
    )
    return Responsibility(
        name=NAME,
        description=DESCRIPTION,
        brief=BRIEF,
        grant=grant,
        accepts=_accepts,
        objective=_objective,
        verify=verify,
        tags=("vault", "steward", "demonstration"),
    )
