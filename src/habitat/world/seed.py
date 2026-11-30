"""Seed the synthetic sandbox: a git-backed vault, an empty inbox and owner-context records.

Idempotent: a second call adds no files, commits or records. A non-empty vault that this module did not create
is never modified; seeding into it raises ``WorldSeedError``.
"""
from __future__ import annotations

import json
import os
import subprocess
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path

from habitat.contracts import HabitatError, MemoryRecord, MemoryService

PROFILES: tuple[str, ...] = ("researcher", "operator")
MARKER = ".habitat-sandbox"
_ALL_STATUSES = ("active", "proposed", "superseded", "retracted")
_GIT_IDENTITY = (
    "-c", "user.name=Habitat Sandbox",
    "-c", "user.email=sandbox@habitat.invalid",
    "-c", "commit.gpgsign=false",
    "-c", "core.autocrlf=false",
    "-c", "init.defaultBranch=main",
)


class WorldSeedError(HabitatError):
    code = "world.seed_error"


def _profile_root(profile: str) -> Traversable:
    if profile not in PROFILES:
        raise WorldSeedError(f"unknown profile {profile!r}; choose one of {', '.join(PROFILES)}")
    return resources.files("habitat.world").joinpath("profiles", profile)


def load_profile_records(profile: str = "researcher") -> list[MemoryRecord]:
    raw = json.loads(_profile_root(profile).joinpath("memory.json").read_text(encoding="utf-8"))
    return [MemoryRecord.model_validate(r) for r in raw]


def _git(vault: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env.update({"GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1"})
    return subprocess.run(
        ["git", *_GIT_IDENTITY, "-C", str(vault), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=check, env=env, timeout=60,
    )


def _copy_tree(src: Traversable, dest: Path) -> None:
    for item in src.iterdir():
        if item.name in ("__pycache__",):
            continue
        target = dest / item.name
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            _copy_tree(item, target)
        elif not target.exists():
            target.write_bytes(item.read_bytes())


def _has_commit(vault: Path) -> bool:
    return _git(vault, "rev-parse", "--verify", "-q", "HEAD", check=False).returncode == 0


def _seed_vault(vault: Path, profile: str) -> None:
    marker = vault / MARKER
    if vault.exists() and not vault.is_dir():
        raise WorldSeedError(f"{vault} exists and is not a directory")
    if vault.is_dir() and any(vault.iterdir()):
        if not marker.is_file():
            raise WorldSeedError(
                f"{vault} is a non-empty directory that was not created by the habitat sandbox; refusing to modify it"
            )
        existing = marker.read_text(encoding="utf-8").strip()
        if existing and existing != profile:
            raise WorldSeedError(f"{vault} was seeded with profile {existing!r}, not {profile!r}")
        if _has_commit(vault):
            return  # already seeded: leave the owner's vault (and anything written since) alone
    vault.mkdir(parents=True, exist_ok=True)
    _copy_tree(_profile_root(profile).joinpath("vault"), vault)
    for sub in ("sources", "tasks"):
        (vault / sub).mkdir(exist_ok=True)
        keep = vault / sub / ".gitkeep"
        if not keep.exists():
            keep.write_text("", encoding="utf-8")
    marker.write_text(profile + "\n", encoding="utf-8")
    if not (vault / ".git").exists():
        _git(vault, "init", "-q")
    _git(vault, "add", "-A")
    _git(vault, "commit", "-q", "-m", f"Seed synthetic sandbox vault ({profile} profile, fictional)")


def _seed_memory(memory: MemoryService, profile: str) -> None:
    for record in load_profile_records(profile):
        existing = memory.query(kinds=[record.kind], subject_prefix=record.subject, status=_ALL_STATUSES, limit=200)
        if any(r.id == record.id for r in existing):
            continue
        memory.add(record)


def seed_world(home: Path, memory: MemoryService, *, profile: str = "researcher") -> None:
    """Create ``home/vault`` (git), ``home/inbox`` and the profile's owner-context records. Idempotent."""
    home = Path(home)
    _profile_root(profile)  # validate before touching anything
    home.mkdir(parents=True, exist_ok=True)
    _seed_vault(home / "vault", profile)
    (home / "inbox").mkdir(exist_ok=True)
    _seed_memory(memory, profile)
