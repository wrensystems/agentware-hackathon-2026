"""Inbox watcher: normalise and store each new file in a directory, then move it into ``.processed/``."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

from habitat.contracts.perception import Observation, ObservationStore

from .normaliser import normalise

PROCESSED = ".processed"


class DirectoryInboxWatcher:
    def __init__(self, inbox_dir: Path, store: ObservationStore):
        self.inbox_dir = Path(inbox_dir)
        self.store = store

    def _known(self, observation_id: str) -> bool:
        try:
            self.store.get(observation_id)
            return True
        except Exception:
            return False

    def scan(self) -> list[Observation]:
        if not self.inbox_dir.is_dir():
            return []
        done_dir = self.inbox_dir / PROCESSED
        new: list[Observation] = []
        for path in sorted(self.inbox_dir.iterdir(), key=lambda p: p.name):
            if path.name.startswith(".") or not path.is_file():
                continue
            try:
                raw = path.read_bytes()
            except OSError:
                continue
            obs = normalise(raw, filename=path.name)
            existed = self._known(obs.id)
            stored = self.store.put(obs, raw)
            if not existed:
                new.append(stored)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            try:
                done_dir.mkdir(exist_ok=True)
                os.replace(path, done_dir / f"{stamp}-{path.name}")
            except OSError:
                pass  # stays in the inbox; the idempotent put keeps it from being processed twice
        return new


def create_inbox_watcher(inbox_dir: Path, store: ObservationStore) -> DirectoryInboxWatcher:
    return DirectoryInboxWatcher(inbox_dir, store)
