"""Byte decoding: honour a declared charset, fall back visibly, never drop characters silently."""
from __future__ import annotations

import codecs
import re

from ._builder import Builder

_CT_LINE = re.compile(rb"\A\s*Content-Type:[^\r\n]*?charset\s*=\s*[\"']?([A-Za-z0-9_.:\-]+)", re.I)
_META_CHARSET = re.compile(rb"<meta[^>]+?charset\s*=\s*[\"']?([A-Za-z0-9_.:\-]+)", re.I)

_FRIENDLY = {"utf_8": "utf-8", "utf-8": "utf-8", "cp1252": "cp1252", "latin_1": "latin-1", "iso8859-1": "latin-1",
             "ascii": "ascii", "utf_16": "utf-16", "utf-16": "utf-16"}


def friendly(name: str) -> str:
    try:
        canon = codecs.lookup(name).name
    except LookupError:
        return name
    return _FRIENDLY.get(canon, canon)


def declared_charset(raw: bytes, media_type: str) -> str | None:
    head = raw[:4096]
    m = _CT_LINE.match(head)
    if m:
        return m.group(1).decode("ascii", "replace").lower()
    if media_type == "text/html":
        m = _META_CHARSET.search(head)
        if m:
            return m.group(1).decode("ascii", "replace").lower()
    return None


def decode(raw: bytes, declared: str | None, b: Builder, *, where: str = "document", order: float = 0) -> tuple[str, str]:
    """Return (text, encoding actually used)."""
    if raw.startswith(codecs.BOM_UTF8):
        try:
            return raw[3:].decode("utf-8"), "utf-8"
        except UnicodeDecodeError:
            raw = raw[3:]
    elif raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        try:
            return raw.decode("utf-16"), "utf-16"
        except UnicodeDecodeError:
            pass
    chain: list[str] = []
    declared_ok = None
    if declared:
        try:
            codecs.lookup(declared)
            declared_ok = declared
            chain.append(declared)
        except LookupError:
            b.diag("encoding.unknown", where, f"Declared charset {declared!r} is not a known encoding.", order=order)
    for fb in ("utf-8", "cp1252", "latin-1"):
        if not chain or friendly(fb) not in {friendly(c) for c in chain}:
            chain.append(fb)
    first = chain[0]
    for enc in chain:
        try:
            text = raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
        used = friendly(enc)
        if enc != first:
            if declared_ok:
                b.diag("encoding.mismatch", where,
                       f"Declared charset {friendly(declared_ok)} does not decode these bytes; decoded as {used} instead.",
                       order=order)
            else:
                b.diag("encoding.mismatch", where,
                       f"No charset declared and the bytes are not valid utf-8; decoded as {used} instead.", order=order)
        return text, used
    return raw.decode("latin-1"), "latin-1"  # unreachable: latin-1 decodes every byte
