"""Create-only, idempotent, cancellation-safe commits to the vault's git repository.

Git always runs as an argument list (never a shell) with identity and safety settings passed by ``-c`` so it
works on a machine with no git configuration and no repository hook can run. All git operations for one vault
are serialised by an ``asyncio.Lock``.
"""
from __future__ import annotations

import asyncio
import contextlib
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

TRAILER_MISSION = "Habitat-Mission"
TRAILER_SESSION = "Habitat-Session"
TRAILER_IDEMPOTENCY = "Habitat-Idempotency"

_SAFE_TOKEN = re.compile(r"^[A-Za-z0-9_.:\-]{1,200}$")


class GitError(RuntimeError):
    pass


class NoteExists(Exception):
    def __init__(self, written_by: str | None):
        super().__init__(written_by or "")
        self.written_by = written_by


@dataclass(frozen=True)
class CommitOutcome:
    sha: str
    reconciled: bool


class VaultGit:
    def __init__(self, root: Path) -> None:
        self.root = Path(root).resolve()
        # An empty directory we own: pointing core.hooksPath here means no hook from the repo can run.
        self._hooks_dir = tempfile.mkdtemp(prefix="habitat-nohooks-")
        self._lock: asyncio.Lock | None = None
        self._killed_process = False

    @property
    def lock(self) -> asyncio.Lock:
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    # -- process plumbing ------------------------------------------------------------------------------
    def _argv(self, *args: str) -> list[str]:
        return [
            # Paths are file names, never pathspec patterns: "sources/[ab].md" must not also stage sources/a.md.
            "git", "--literal-pathspecs", "-C", str(self.root),
            "-c", "user.name=Habitat Inhabitant",
            "-c", "user.email=inhabitant@habitat.invalid",
            "-c", f"core.hooksPath={self._hooks_dir}",
            "-c", "commit.gpgsign=false",
            "-c", "core.fsmonitor=false",
            "-c", "core.autocrlf=false",
            "-c", "core.quotepath=false",
            *args,
        ]

    @staticmethod
    def _env() -> dict[str, str]:
        env = dict(os.environ)
        env["GIT_TERMINAL_PROMPT"] = "0"
        env.pop("GIT_DIR", None)
        env.pop("GIT_WORK_TREE", None)
        env.pop("GIT_INDEX_FILE", None)
        return env

    async def run(self, *args: str, check: bool = True) -> tuple[int, str, str]:
        proc = await asyncio.create_subprocess_exec(
            *self._argv(*args),
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self._env(),
        )
        try:
            out, err = await proc.communicate()
        except asyncio.CancelledError:
            # The habitat, not git, decides: stop the process, let it exit, then propagate.
            self._killed_process = True
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            with contextlib.suppress(BaseException):
                await asyncio.shield(proc.wait())
            raise
        rc = proc.returncode or 0
        o, e = out.decode("utf-8", "replace"), err.decode("utf-8", "replace")
        if check and rc != 0:
            raise GitError(f"git {args[0]} failed: {e.strip()[:300]}")
        return rc, o, e

    def run_sync(self, *args: str) -> tuple[int, str]:
        """Blocking variant, used only for rollback so a second cancellation cannot interrupt the cleanup."""
        p = subprocess.run(  # noqa: S603 - argument list, no shell
            self._argv(*args), stdin=subprocess.DEVNULL, capture_output=True, env=self._env(), timeout=60,
        )
        return p.returncode, p.stdout.decode("utf-8", "replace")

    # -- queries ---------------------------------------------------------------------------------------
    async def has_head(self) -> bool:
        rc, _, _ = await self.run("rev-parse", "--verify", "-q", "HEAD", check=False)
        return rc == 0

    async def find_by_key(self, key: str) -> str | None:
        if not await self.has_head():
            return None
        _, out, _ = await self.run(
            "log", "--format=%H", "--fixed-strings", f"--grep={TRAILER_IDEMPOTENCY}: {key}", "HEAD",
        )
        shas = out.split()
        return shas[0] if shas else None

    def _find_by_key_sync(self, key: str) -> str | None:
        rc, out = self.run_sync(
            "log", "--format=%H", "--fixed-strings", f"--grep={TRAILER_IDEMPOTENCY}: {key}", "HEAD",
        )
        shas = out.split() if rc == 0 else []
        return shas[0] if shas else None

    async def written_by(self, relpath: str) -> str | None:
        if not await self.has_head():
            return None
        _, out, _ = await self.run("log", "--format=%B", "HEAD", "--", relpath, check=False)
        for line in out.splitlines():
            if line.startswith(f"{TRAILER_MISSION}:"):
                return line.split(":", 1)[1].strip() or None
        return None

    # -- the effect ------------------------------------------------------------------------------------
    async def add_and_commit(self, relpath: str, subject: str, trailers: dict[str, str]) -> str:
        """Stage one path and commit only that path. Separate method so tests can slow it down."""
        await self.run("add", "--", relpath)
        message_trailers = "\n".join(f"{k}: {v}" for k, v in trailers.items())
        await self.run("commit", "--no-verify", "-q", "-m", subject, "-m", message_trailers, "--", relpath)
        _, out, _ = await self.run("rev-parse", "HEAD")
        return out.strip()

    async def create_file_and_commit(
        self, relpath: str, abspath: Path, data: bytes, *, subject: str,
        mission_id: str, session_id: str, idempotency_key: str,
    ) -> CommitOutcome:
        """Reconcile by idempotency key, then create ``abspath`` exclusively and commit it.

        Raises ``NoteExists`` if the file exists and was not written by this idempotency key. On any failure
        or cancellation before the commit lands, the file is removed and unstaged before the error propagates.
        """
        for token in (mission_id, session_id, idempotency_key):
            if not _SAFE_TOKEN.match(token):
                raise GitError("identifier contains characters that cannot be recorded safely")
        trailers = {
            TRAILER_MISSION: mission_id,
            TRAILER_SESSION: session_id,
            TRAILER_IDEMPOTENCY: idempotency_key,
        }
        async with self.lock:
            existing = await self.find_by_key(idempotency_key)
            if existing:
                return CommitOutcome(existing, True)
            if abspath.exists() or abspath.is_symlink():
                raise NoteExists(await self.written_by(relpath))
            created_dirs = _make_parents(abspath.parent, self.root)
            try:
                with open(abspath, "xb") as fh:  # exclusive creation: never overwrite
                    fh.write(data)
            except FileExistsError:
                _remove_dirs(created_dirs)
                raise NoteExists(None) from None
            except BaseException:
                _remove_dirs(created_dirs)
                raise
            try:
                sha = await self.add_and_commit(relpath, subject, trailers)
            except BaseException:
                self._rollback(relpath, abspath, created_dirs, idempotency_key)
                raise
            return CommitOutcome(sha, False)

    def _rollback(
        self, relpath: str, abspath: Path, created_dirs: list[Path], key: str,
    ) -> None:
        """Undo a half-done effect. If the commit actually landed, the effect stands and nothing is undone."""
        if self._find_by_key_sync(key):
            return
        if self._killed_process:
            # We killed a git process of ours while holding the lock; a lock file it left behind is ours.
            self._killed_process = False
            with contextlib.suppress(OSError):
                (self.root / ".git" / "index.lock").unlink()
        rc, _ = self.run_sync("rev-parse", "--verify", "-q", "HEAD")
        if rc == 0:
            self.run_sync("reset", "-q", "--", relpath)
        else:
            self.run_sync("rm", "--cached", "-q", "--ignore-unmatch", "--", relpath)
        with contextlib.suppress(FileNotFoundError):
            abspath.unlink()
        _remove_dirs(created_dirs)


def _make_parents(directory: Path, root: Path) -> list[Path]:
    """mkdir -p, returning the directories actually created (deepest last) so a rollback can remove them."""
    missing: list[Path] = []
    d = directory
    while d != root and not d.exists():
        missing.append(d)
        d = d.parent
    for m in reversed(missing):
        m.mkdir(exist_ok=True)
    return list(reversed(missing))


def _remove_dirs(created: list[Path]) -> None:
    for d in reversed(created):
        with contextlib.suppress(OSError):
            d.rmdir()  # only succeeds when empty
