"""Conversation threads as habitat state (see ``habitat.contracts.conversation``)."""
from __future__ import annotations

from datetime import datetime

from habitat.contracts import ConversationStore, K, Ledger, Message, NotFound, Thread, new_id, utcnow
from habitat.store import Database

_DDL = """
CREATE TABLE IF NOT EXISTS conv_threads (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, kind TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS conv_messages (
    id TEXT PRIMARY KEY, thread_id TEXT NOT NULL REFERENCES conv_threads(id), role TEXT NOT NULL, text TEXT NOT NULL,
    mission_id TEXT, session_id TEXT, runtime TEXT, ts TEXT NOT NULL, n INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS conv_messages_thread ON conv_messages(thread_id, n);
"""

MAX_TEXT = 8000


def _thread(row) -> Thread:
    return Thread(id=row["id"], title=row["title"], kind=row["kind"],
                  created_at=datetime.fromisoformat(row["created_at"]), updated_at=datetime.fromisoformat(row["updated_at"]))


def _message(row) -> Message:
    return Message(id=row["id"], thread_id=row["thread_id"], role=row["role"], text=row["text"],
                   mission_id=row["mission_id"], session_id=row["session_id"], runtime=row["runtime"],
                   ts=datetime.fromisoformat(row["ts"]))


class SqliteConversationStore:
    def __init__(self, db: Database, ledger: Ledger):
        self._db, self._ledger = db, ledger
        db.script(_DDL)

    def open_thread(self, *, title: str = "", kind: str = "conversation") -> Thread:
        now = utcnow().isoformat()
        tid = new_id("thr")
        self._db.execute("INSERT INTO conv_threads(id, title, kind, created_at, updated_at) VALUES (?,?,?,?,?)",
                         (tid, title[:120], kind, now, now))
        return self.thread(tid)

    def notices(self) -> Thread:
        row = self._db.one("SELECT * FROM conv_threads WHERE kind = 'notices' ORDER BY created_at LIMIT 1")
        return _thread(row) if row else self.open_thread(title="Notices", kind="notices")

    def threads(self) -> list[Thread]:
        return [_thread(r) for r in self._db.query("SELECT * FROM conv_threads ORDER BY updated_at DESC")]

    def thread(self, thread_id: str) -> Thread:
        row = self._db.one("SELECT * FROM conv_threads WHERE id = ?", (thread_id,))
        if row is None:
            raise NotFound(f"no conversation {thread_id}")
        return _thread(row)

    def append(self, thread_id: str, *, role: str, text: str, mission_id: str | None = None,
               session_id: str | None = None, runtime: str | None = None) -> Message:
        thread = self.thread(thread_id)
        text = (text or "").strip()[:MAX_TEXT]
        now = utcnow().isoformat()
        mid = new_id("msg")
        with self._db.transaction() as db:
            n = db.one("SELECT COALESCE(MAX(n), 0) + 1 AS n FROM conv_messages WHERE thread_id = ?", (thread_id,))["n"]
            db.execute("INSERT INTO conv_messages(id, thread_id, role, text, mission_id, session_id, runtime, ts, n)"
                       " VALUES (?,?,?,?,?,?,?,?,?)", (mid, thread_id, role, text, mission_id, session_id, runtime, now, n))
            title = thread.title or (text[:60] if role == "owner" else "")
            db.execute("UPDATE conv_threads SET updated_at = ?, title = ? WHERE id = ?", (now, title, thread_id))
            kind = {"owner": K.OWNER_SAID, "inhabitant": K.INHABITANT_SAID}.get(role, K.HABITAT_SAID)
            actor = "owner" if role == "owner" else (f"inhabitant:{session_id}" if role == "inhabitant" else "habitat")
            self._ledger.append(kind, mission_id=mission_id, session_id=session_id, actor=actor,
                                data={"thread_id": thread_id, "message_id": mid, "role": role, "text": text,
                                      "runtime": runtime, "thread_kind": thread.kind})
        return _message(self._db.one("SELECT * FROM conv_messages WHERE id = ?", (mid,)))

    def messages(self, thread_id: str, *, limit: int = 200, before: str | None = None) -> list[Message]:
        if before:
            ref = self._db.one("SELECT n FROM conv_messages WHERE id = ?", (before,))
            rows = self._db.query("SELECT * FROM conv_messages WHERE thread_id = ? AND n < ? ORDER BY n DESC LIMIT ?",
                                  (thread_id, ref["n"] if ref else 0, limit))
        else:
            rows = self._db.query("SELECT * FROM conv_messages WHERE thread_id = ? ORDER BY n DESC LIMIT ?", (thread_id, limit))
        return [_message(r) for r in reversed(rows)]


def create_conversations(db: Database, ledger: Ledger) -> ConversationStore:
    return SqliteConversationStore(db, ledger)
