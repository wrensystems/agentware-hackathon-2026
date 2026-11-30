"""Mission facts: what a mission has legitimately encountered, persisted in SQLite.

Egress rules are provenance checks against these facts: a URL may be fetched only if it arrived through a
trusted channel, and protected text may never leave the habitat.
"""
from __future__ import annotations

from urllib.parse import urlsplit, urlunsplit

from habitat.contracts.common import utcnow
from habitat.store import Database

_DDL = """
CREATE TABLE IF NOT EXISTS gov_fact_urls (
    mission_id TEXT NOT NULL,
    url TEXT NOT NULL,
    origin TEXT NOT NULL,
    added_at TEXT NOT NULL,
    PRIMARY KEY (mission_id, url)
);
CREATE TABLE IF NOT EXISTS gov_fact_protected (
    mission_id TEXT NOT NULL,
    text TEXT NOT NULL,
    origin TEXT NOT NULL,
    added_at TEXT NOT NULL,
    PRIMARY KEY (mission_id, text)
);
"""

_DEFAULT_PORTS = {"http": 80, "https": 443}
_IDENTIFIER_ORIGIN = "source-identifier"   # kept out of web egress only; see MissionFacts.note_source


def normalise_url(url: str) -> str | None:
    """Lower-case scheme and host, drop the fragment and a default port; keep path and query byte-exact.
    Returns None for anything that is not an absolute URL with a host."""
    if not isinstance(url, str) or not url or len(url) > 4096:
        return None
    if any(ord(c) < 0x21 or ord(c) == 0x7F for c in url):
        return None
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    scheme = parts.scheme.lower()
    host = parts.hostname  # already lower-cased, brackets stripped
    if not scheme or not host:
        return None
    if ":" in host:
        host = f"[{host}]"
    netloc = host
    if port is not None and _DEFAULT_PORTS.get(scheme) != port:
        netloc = f"{host}:{port}"
    if "@" in parts.netloc:
        netloc = parts.netloc.rsplit("@", 1)[0] + "@" + netloc
    path = parts.path or ("/" if scheme in _DEFAULT_PORTS else "")
    return urlunsplit((scheme, netloc, path, parts.query, ""))


class SqliteMissionFacts:
    def __init__(self, db: Database):
        self._db = db
        db.script(_DDL)

    def add_urls(self, mission_id: str, urls: list[str], *, origin: str) -> None:
        now = utcnow().isoformat()
        for url in urls:
            norm = normalise_url(url)
            if norm is None:
                continue
            self._db.execute(
                "INSERT OR IGNORE INTO gov_fact_urls (mission_id, url, origin, added_at) VALUES (?, ?, ?, ?)",
                (mission_id, norm, origin, now),
            )

    def knows_url(self, mission_id: str, url: str) -> bool:
        norm = normalise_url(url)
        if norm is None:
            return False
        row = self._db.one("SELECT url FROM gov_fact_urls WHERE mission_id = ? AND url = ?", (mission_id, norm))
        return row is not None and row["url"] == norm

    def add_protected(self, mission_id: str, texts: list[str], *, origin: str) -> None:
        now = utcnow().isoformat()
        for text in texts:
            if isinstance(text, str) and text:
                self._db.execute(
                    "INSERT OR IGNORE INTO gov_fact_protected (mission_id, text, origin, added_at) VALUES (?, ?, ?, ?)",
                    (mission_id, text, origin, now),
                )

    def protected(self, mission_id: str) -> list[str]:
        rows = self._db.query(
            "SELECT text FROM gov_fact_protected WHERE mission_id = ? AND origin != ? ORDER BY added_at",
            (mission_id, _IDENTIFIER_ORIGIN))
        return [r["text"] for r in rows]

    def note_source(self, mission_id: str, text: str) -> None:
        from .egress import identifier_tokens

        self.add_protected(mission_id, sorted(identifier_tokens(text)), origin=_IDENTIFIER_ORIGIN)

    def identifiers(self, mission_id: str) -> list[str]:
        rows = self._db.query(
            "SELECT text FROM gov_fact_protected WHERE mission_id = ? AND origin = ? ORDER BY text",
            (mission_id, _IDENTIFIER_ORIGIN))
        return [r["text"] for r in rows]
