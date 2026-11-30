"""local-folder: read the owner's notes, journals and dreams from folders the operator chose at start.

Roots come only from ``HABITAT_KNOWLEDGE_DIRS`` (``os.pathsep``-separated absolute folders), read once at attach.
The folder is never written to. Symlinks are not followed; anything resolving outside its root is refused.
Provenance: each file is ingested under the name ``folder:<root name>/<relative path>``, which becomes the
``source`` of every record it produces; the habitat also keeps the path -> content-hash mapping in its own table.
"""
from __future__ import annotations

import hashlib
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from habitat.contracts.connectors import ConnectionStatus

from ._base import action, info

EXTENSIONS = (".md", ".txt", ".csv", ".json")
MAX_FILE_BYTES = 512 * 1024
MAX_FILES_PER_SYNC = 500

_DDL = """
CREATE TABLE IF NOT EXISTS connector_folder_files (
    root TEXT NOT NULL,
    relpath TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    size INTEGER NOT NULL,
    records INTEGER NOT NULL DEFAULT 0,
    synced_at TEXT NOT NULL,
    PRIMARY KEY (root, relpath)
);
"""

_FRONTMATTER = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.S)


def split_frontmatter(text: str) -> tuple[list[str], str]:
    """Strip Obsidian-style YAML frontmatter; return (tags, body). Only ``tags`` is read; the rest is dropped."""
    m = _FRONTMATTER.match(text)
    if not m:
        return [], text
    tags: list[str] = []
    lines = m.group(1).splitlines()
    for i, line in enumerate(lines):
        key, sep, rest = line.partition(":")
        if not sep or key.strip().lower() not in ("tags", "tag"):
            continue
        rest = rest.strip()
        if rest:
            tags += [t for t in re.split(r"[,\s]+", rest.strip("[]")) if t]
        else:
            for item in lines[i + 1:]:
                s = item.strip()
                if not s.startswith("-"):
                    break
                tags.append(s[1:].strip())
    clean = []
    for t in tags:
        t = t.strip().strip("'\"").lstrip("#")
        if t and re.fullmatch(r"[\w/.-]{1,64}", t):
            clean.append(t)
    return clean, text[m.end():]


def parse_roots(value: str | None) -> list[Path]:
    roots: list[Path] = []
    for part in (value or "").split(os.pathsep):
        part = part.strip()
        if not part:
            continue
        p = Path(part)
        if p.is_absolute():
            roots.append(p)
    return roots


class FolderConnector:
    name = "local-folder"

    def __init__(self, roots: list[Path], *, db: Any, life: Any, max_file_bytes: int = MAX_FILE_BYTES,
                 max_files: int = MAX_FILES_PER_SYNC):
        self._roots = list(roots)
        self._db, self._life = db, life
        self._max_bytes, self._max_files = max_file_bytes, max_files
        self._last_sync: str | None = None
        self._last: dict[str, Any] | None = None
        db.script(_DDL)

    @classmethod
    def from_env(cls, env: Mapping[str, str], *, db: Any, life: Any) -> "FolderConnector":
        return cls(parse_roots(env.get("HABITAT_KNOWLEDGE_DIRS")), db=db, life=life)

    def info(self) -> dict[str, Any]:
        common = dict(name=self.name, title="Local folders", territory="knowledge / journals / dreams")
        if not self._roots:
            return info(**common, status=ConnectionStatus.AVAILABLE, access="none",
                        summary="Not connected. The habitat reads no folder until the operator names one at start.",
                        requires=["Start the habitat with HABITAT_KNOWLEDGE_DIRS set to the folder(s) you choose"])
        tracked = self._db.one("SELECT COUNT(*) AS n FROM connector_folder_files")
        detail: dict[str, Any] = {
            "Folders": ", ".join(r.name or str(r) for r in self._roots),
            "File types": " ".join(EXTENSIONS),
            "Limits": f"{self._max_bytes // 1024} KB per file, {self._max_files} files per sync",
            "Files tracked": int(tracked["n"]) if tracked else 0,
            "Writes to the folder": "never",
            "Provenance": "records carry source folder:<folder>/<relative path>",
        }
        if self._last:
            detail["Last sync"] = ", ".join(f"{k} {v}" for k, v in self._last.items() if isinstance(v, int))
        if not self._life:
            return info(**common, status=ConnectionStatus.ERROR, access="read", detail=detail,
                        summary="Folders are configured but the life organ is not present to receive them.")
        return info(**common, status=ConnectionStatus.CONNECTED, access="read", detail=detail,
                    last_sync=self._last_sync,
                    summary=f"Reads {len(self._roots)} folder(s) chosen by the operator; never writes to them.",
                    actions=[action("sync", "Sync now")])

    def act(self, action_name: str, args: dict[str, Any]) -> dict[str, Any]:
        if action_name != "sync":
            raise KeyError(action_name)
        if not self._roots:
            raise ValueError("no folders configured")
        if not self._life:
            raise ValueError("the life organ is not present")
        return self.sync()

    def sync(self) -> dict[str, Any]:
        seen = new = changed = unchanged = added = 0
        skipped: list[dict[str, str]] = []
        diagnostics: list[str] = []
        capped = False
        for root in self._roots:
            try:
                base = root.resolve(strict=True)
            except OSError:
                skipped.append({"file": root.name or str(root), "reason": "folder not found"})
                continue
            if not base.is_dir():
                skipped.append({"file": root.name, "reason": "not a folder"})
                continue
            label = base.name or "root"
            for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
                here = Path(dirpath)
                dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and not (here / d).is_symlink())
                for fname in sorted(filenames):
                    path = here / fname
                    rel = path.relative_to(base).as_posix()
                    if fname.startswith("."):
                        continue
                    if path.suffix.lower() not in EXTENSIONS:
                        skipped.append({"file": rel, "reason": "unsupported type"})
                        continue
                    if path.is_symlink():
                        skipped.append({"file": rel, "reason": "symlink not followed"})
                        continue
                    try:
                        real = path.resolve(strict=True)
                        real.relative_to(base)
                    except (OSError, ValueError):
                        skipped.append({"file": rel, "reason": "outside the folder"})
                        continue
                    if seen >= self._max_files:
                        capped = True
                        break
                    seen += 1
                    try:
                        size = real.stat().st_size
                        if size > self._max_bytes:
                            skipped.append({"file": rel, "reason": f"larger than {self._max_bytes // 1024} KB"})
                            continue
                        raw = real.read_bytes()
                    except OSError:
                        skipped.append({"file": rel, "reason": "unreadable"})
                        continue
                    digest = hashlib.sha256(raw).hexdigest()
                    row = self._db.one("SELECT sha256 FROM connector_folder_files WHERE root=? AND relpath=?",
                                       (label, rel))
                    if row and row["sha256"] == digest:
                        unchanged += 1
                        continue
                    try:
                        text = raw.decode("utf-8-sig")
                    except UnicodeDecodeError:
                        skipped.append({"file": rel, "reason": "not UTF-8 text"})
                        continue
                    tags: list[str] = []
                    if path.suffix.lower() in (".md", ".txt"):
                        tags, text = split_frontmatter(text)
                    provenance = f"folder:{label}/{rel}"
                    result = self._life.ingest(provenance, text, extra_tags=["connector:local-folder", *tags])
                    added += int(result.added)
                    diagnostics += list(result.diagnostics)[:5]
                    if row:
                        changed += 1
                    else:
                        new += 1
                    now = datetime.now(timezone.utc).isoformat()
                    self._db.execute(
                        "INSERT INTO connector_folder_files (root, relpath, sha256, size, records, synced_at) "
                        "VALUES (?,?,?,?,?,?) ON CONFLICT(root, relpath) DO UPDATE SET sha256=excluded.sha256, "
                        "size=excluded.size, records=excluded.records, synced_at=excluded.synced_at",
                        (label, rel, digest, size, int(result.added), now))
                if capped:
                    break
            if capped:
                break
        if capped:
            diagnostics.append(f"stopped at the per-sync cap of {self._max_files} files; sync again for the rest")
        self._last_sync = datetime.now(timezone.utc).isoformat()
        out = {"files_seen": seen, "new": new, "changed": changed, "unchanged": unchanged,
               "skipped": len(skipped), "records_added": added, "capped": capped}
        self._last = dict(out)
        return {**out, "skipped_files": skipped[:200], "diagnostics": diagnostics[:50]}
