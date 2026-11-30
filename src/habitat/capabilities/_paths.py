"""Vault path jail. Every vault path an inhabitant supplies passes through here before touching disk."""
from __future__ import annotations

import re
from pathlib import Path, PurePosixPath

_WINDOWS_RESERVED = {
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}
_BAD_CHARS = re.compile(r'[\x00-\x1f\x7f<>:"|?*\\]')


class PathRefused(ValueError):
    """The path is not an acceptable vault path. The message is safe to show the inhabitant."""


def jail(vault_root: Path, raw: str, *, require_md: bool) -> tuple[str, Path]:
    """Return ``(normalised relative POSIX path, absolute path)`` or raise ``PathRefused``.

    Refuses: empty, absolute or drive paths, backslashes, ``..``/``.`` components, hidden components
    (anything starting with ``.``, which covers ``.git``), reserved device names, control characters,
    non-``.md`` files when ``require_md``, and anything that resolves outside the vault (e.g. via symlinks).
    """
    if not isinstance(raw, str) or not raw.strip():
        raise PathRefused("path must be a non-empty vault-relative path")
    if raw.startswith("/") or raw.startswith("~") or re.match(r"^[A-Za-z]:", raw):
        raise PathRefused("path must be relative to the vault, not absolute")
    if _BAD_CHARS.search(raw):
        raise PathRefused("path contains forbidden characters (use forward slashes, no control characters)")
    parts = PurePosixPath(raw).parts
    if not parts:
        raise PathRefused("path is empty")
    for part in raw.split("/"):
        if part in ("", ".", ".."):
            raise PathRefused("path must not contain empty, '.' or '..' components")
        if part.startswith("."):
            raise PathRefused("hidden files and directories (starting with '.') are not accessible")
        if part.split(".")[0].lower() in _WINDOWS_RESERVED or part.endswith((" ", ".")):
            raise PathRefused(f"'{part}' is not a portable file name")
    if require_md and not raw.lower().endswith(".md"):
        raise PathRefused("only Markdown notes ending in .md may be written")
    root = vault_root.resolve()
    target = (root / Path(*parts)).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        raise PathRefused("path resolves outside the vault") from None
    if target == root:
        raise PathRefused("path must name a file")
    return "/".join(parts), target
