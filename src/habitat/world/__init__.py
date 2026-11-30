"""The synthetic sandbox the demonstration runs in. Everything here is fictional and says so.

``seed_world(home, memory, profile=...)`` creates ``home/vault`` (a git repository holding a small interlinked
Markdown vault for a fictional owner), an empty ``home/inbox``, and the owner-context records for that profile.
Profiles live as package data under ``profiles/<profile>/`` (``vault/`` and ``memory.json``).
"""
from __future__ import annotations

from .seed import PROFILES, WorldSeedError, load_profile_records, seed_world

__all__ = ["PROFILES", "WorldSeedError", "load_profile_records", "seed_world"]
