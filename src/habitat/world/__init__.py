"""The synthetic sandbox the demonstration runs in. Everything here is fictional and says so.

``seed_world(home, memory, profile=...)`` creates ``home/vault`` (a git repository holding a small interlinked
Markdown vault for a fictional owner), an empty ``home/inbox``, and the owner-context records for that profile.
Profiles live as package data under ``profiles/<profile>/`` (``vault/`` and ``memory.json``).
"""
from __future__ import annotations

from pathlib import Path

from .seed import PROFILES, WorldSeedError, load_profile_records, seed_world


def demo_sources(profile: str = "researcher") -> list[Path]:
    """Self-authored, clearly synthetic inbound sources bundled for the demonstration, in delivery order."""
    root = Path(__file__).parent / "demo_sources" / profile
    return sorted(p for p in root.glob("*") if p.is_file()) if root.is_dir() else []


__all__ = ["PROFILES", "WorldSeedError", "demo_sources", "load_profile_records", "seed_world"]
