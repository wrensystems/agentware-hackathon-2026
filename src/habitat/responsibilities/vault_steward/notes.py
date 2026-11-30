"""Small, tolerant readers for steward notes: a YAML-subset frontmatter parser and a section splitter.

Deliberately not a YAML implementation. It understands ``key: scalar``, inline lists ``[a, b]`` and block
lists (``- a`` lines under an empty key), which is all a steward note uses. It never raises.
"""
from __future__ import annotations

import re
from typing import Any

_KEY = re.compile(r"^([A-Za-z_][A-Za-z0-9_\-]*)\s*:\s*(.*)$")
_HEADING = re.compile(r"^##\s+(.+?)\s*#*\s*$")


def _unquote(value: str) -> str:
    v = value.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    return v


def _split_inline(body: str) -> list[str]:
    items: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    for ch in body:
        if quote:
            if ch == quote:
                quote = None
            buf.append(ch)
        elif ch in "\"'":
            quote = ch
            buf.append(ch)
        elif ch == ",":
            items.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    items.append("".join(buf))
    return [_unquote(i) for i in items if i.strip()]


def _scalar_or_list(raw: str) -> Any:
    v = raw.strip()
    # strip a trailing comment on unquoted values
    if v and v[0] not in "\"'" and " #" in v:
        v = v.split(" #", 1)[0].rstrip()
    if v.startswith("[") and v.endswith("]"):
        return _split_inline(v[1:-1])
    return _unquote(v)


def split_frontmatter(text: str) -> tuple[dict[str, Any] | None, str]:
    """Return ``(frontmatter, body)``. ``frontmatter`` is None when there is no well-formed block."""
    if not isinstance(text, str):
        return None, ""
    t = text.lstrip(chr(0xFEFF))  # byte-order mark
    lines = t.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, t
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() in ("---", "..."):
            end = i
            break
    if end is None:
        return None, t
    data: dict[str, Any] = {}
    current: str | None = None
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        stripped = line.strip()
        if stripped.startswith("- ") or stripped == "-":
            if current is not None:
                existing = data.get(current)
                if not isinstance(existing, list):
                    existing = []
                item = _unquote(stripped[1:].strip())
                if item:
                    existing.append(item)
                data[current] = existing
            continue
        m = _KEY.match(stripped)
        if not m:
            continue
        key, value = m.group(1), m.group(2)
        data[key] = _scalar_or_list(value) if value.strip() else ""
        current = key
    return data, "\n".join(lines[end + 1:])


def as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    s = str(value).strip()
    if not s or s.lower() in ("none", "null", "~"):
        return []
    return [s]


def sections(body: str) -> list[tuple[str, str]]:
    """Level-two sections in document order: ``[(heading, content), ...]``."""
    out: list[tuple[str, str]] = []
    heading: str | None = None
    buf: list[str] = []
    in_fence = False
    for line in body.splitlines():
        if line.strip().startswith("```"):
            in_fence = not in_fence
        m = None if in_fence else _HEADING.match(line)
        if m:
            if heading is not None:
                out.append((heading, "\n".join(buf).strip()))
            heading, buf = m.group(1).strip(), []
        elif heading is not None:
            buf.append(line)
    if heading is not None:
        out.append((heading, "\n".join(buf).strip()))
    return out


def norm_heading(h: str) -> str:
    return re.sub(r"\s+", " ", h.strip().strip("*_").strip()).casefold()
