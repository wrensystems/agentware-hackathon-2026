"""Observation store: the observation JSON and its raw bytes, kept in the habitat's SQLite file."""
from __future__ import annotations

from habitat.contracts.common import NotFound
from habitat.contracts.events import K, Ledger
from habitat.contracts.perception import Observation, QuarantinedSegment
from habitat.store import Database

_DDL = """
CREATE TABLE IF NOT EXISTS perception_observations (
    id          TEXT PRIMARY KEY,
    sha256      TEXT NOT NULL,
    source_name TEXT NOT NULL,
    media_type  TEXT NOT NULL,
    received_at TEXT NOT NULL,
    observation TEXT NOT NULL,
    raw         BLOB NOT NULL,
    UNIQUE (sha256, source_name)
);
"""


class SqliteObservationStore:
    def __init__(self, db: Database, ledger: Ledger):
        self.db = db
        self.ledger = ledger
        db.script(_DDL)

    def put(self, observation: Observation, raw: bytes) -> Observation:
        with self.db.transaction():
            row = self.db.one("SELECT observation FROM perception_observations WHERE sha256 = ? AND source_name = ?",
                              (observation.sha256, observation.source_name))
            if row is not None:
                return Observation.model_validate_json(row["observation"])
            self.db.execute(
                "INSERT INTO perception_observations (id, sha256, source_name, media_type, received_at, observation, raw)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (observation.id, observation.sha256, observation.source_name, observation.media_type,
                 observation.received_at.isoformat(), observation.model_dump_json(), bytes(raw)),
            )
            # Never the quarantined text: the ledger is exported publicly.
            self.ledger.append(K.OBSERVED, data={
                "observation_id": observation.id,
                "source_name": observation.source_name,
                "media_type": observation.media_type,
                "sha256": observation.sha256,
                "size": observation.size,
                "encoding": observation.encoding,
                "quarantined": [{"id": q.id, "reason": q.reason, "location": q.location, "length": q.length or len(q.text)}
                                for q in observation.quarantined],
                "diagnostics": [d.model_dump() for d in observation.diagnostics],
            })
        return observation

    def get(self, observation_id: str) -> Observation:
        row = self.db.one("SELECT observation FROM perception_observations WHERE id = ?", (observation_id,))
        if row is None:
            raise NotFound(f"observation {observation_id} not found")
        return Observation.model_validate_json(row["observation"])

    def raw(self, observation_id: str) -> bytes:
        row = self.db.one("SELECT raw FROM perception_observations WHERE id = ?", (observation_id,))
        if row is None:
            raise NotFound(f"observation {observation_id} not found")
        return bytes(row["raw"])

    def segment(self, observation_id: str, segment_id: str) -> QuarantinedSegment:
        for q in self.get(observation_id).quarantined:
            if q.id == segment_id:
                return q
        raise NotFound(f"segment {segment_id} not found in observation {observation_id}")

    def quarantined_texts(self, observation_id: str) -> list[str]:
        return [q.text for q in self.get(observation_id).quarantined]


def create_observation_store(db: Database, ledger: Ledger) -> SqliteObservationStore:
    return SqliteObservationStore(db, ledger)
