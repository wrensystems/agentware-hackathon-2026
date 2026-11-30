"""Inhabitants: replaceable runtimes the habitat summons, one short-lived process per attempt.

The habitat is the active party. Deterministic code notices that work exists, issues a session with
scoped authority, starts a runtime process with nothing but two habitat URLs and a token, and — when
the process is gone, however it went — verifies or releases the mission. The runtime's own memory is
never an authority for anything.
"""
from .supervisor import RUNTIMES, Supervisor, inhabitant_env

__all__ = ["RUNTIMES", "Supervisor", "inhabitant_env"]
