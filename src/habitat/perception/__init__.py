"""Perception: inbound items become Observations. The inhabitant sees what a human would see.

Public interface (see ``habitat.contracts.perception``):

- ``normalise(raw, *, filename, declared_media_type=None, now=None) -> Observation`` — pure, never raises.
- ``create_observation_store(db, ledger) -> ObservationStore``
- ``create_inbox_watcher(inbox_dir, store) -> InboxWatcher``
"""
from .normaliser import MAX_BYTES, detect_media_type, normalise
from .store import SqliteObservationStore, create_observation_store
from .watcher import DirectoryInboxWatcher, create_inbox_watcher

__all__ = [
    "MAX_BYTES",
    "DirectoryInboxWatcher",
    "SqliteObservationStore",
    "create_inbox_watcher",
    "create_observation_store",
    "detect_media_type",
    "normalise",
]
