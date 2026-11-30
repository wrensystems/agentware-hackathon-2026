"""``normalise``: raw bytes in, an Observation out. Pure, deterministic, model-free, never raises."""
from __future__ import annotations

import hashlib
import re
from datetime import datetime
from pathlib import PurePath
from typing import Any

from habitat.contracts.common import utcnow
from habitat.contracts.perception import Diagnostic, Observation, QuarantinedSegment

from ._builder import Builder, apply_replacements, resolve
from ._decode import declared_charset, decode
from ._email import normalise_email
from ._html import extract_html
from ._tabular import normalise_csv, normalise_json, to_number
from ._text import check_invoice, looks_like_transcript, parse_transcript, protect, scan_dates

MAX_BYTES = 2 * 1024 * 1024
KNOWN = {"text/html", "message/rfc822", "text/csv", "application/json", "text/markdown", "text/plain"}
_EXT = {
    ".html": "text/html", ".htm": "text/html", ".xhtml": "text/html", ".eml": "message/rfc822",
    ".csv": "text/csv", ".tsv": "text/csv", ".json": "application/json", ".md": "text/markdown",
    ".markdown": "text/markdown", ".txt": "text/plain", ".text": "text/plain", ".log": "text/plain",
}
_URL = re.compile(r"https?://[^\s<>\"'`)\]]+", re.I)


def detect_media_type(raw: bytes, filename: str, declared: str | None = None) -> str:
    if declared:
        d = declared.split(";")[0].strip().lower()
        if d in KNOWN:
            return d
    ext = PurePath(filename).suffix.lower()
    if ext in _EXT:
        return _EXT[ext]
    head = raw[:2048].lstrip().lower()
    if head.startswith((b"<!doctype html", b"<html")) or b"<body" in head:
        return "text/html"
    if head.startswith((b"{", b"[")):
        return "application/json"
    if re.match(rb"(?:(?:from|to|subject|date|received|mime-version|message-id|return-path)\s*:[^\n]*\r?\n)+", head):
        return "message/rfc822"
    return "text/plain"


def observation_id(filename: str, sha: str) -> str:
    return "obs_" + hashlib.sha256(f"{filename}\0{sha}".encode("utf-8")).hexdigest()[:12]


def check_tables(tables: list[list[list[str]]], b: Builder) -> None:
    """Line arithmetic in rendered tables: unit price x quantity should equal the row total."""
    for t_i, rows in enumerate(tables, 1):
        head = [h.lower() for h in rows[0]]

        def find(*words: str) -> int | None:
            return next((i for i, h in enumerate(head) if any(w in h for w in words)), None)

        price, qty, total = find("price", "rate", "cost"), find("qty", "quantity"), find("total", "amount")
        if price is None or qty is None or total is None or len({price, qty, total}) < 3:
            continue
        for r_i, row in enumerate(rows[1:], 2):
            if max(price, qty, total) >= len(row):
                continue
            p, q, t = (to_number(row[i]) for i in (price, qty, total))
            if p is None or q is None or t is None:
                continue
            if abs(p * q - t) > 0.005:
                b.diag("arith.total_mismatch", f"table {t_i}, row {r_i}",
                       f"{row[price]} x {row[qty]} = {p * q:.2f}, but the row total is {row[total]}.",
                       order=50_000 + r_i)


def _norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def normalise(raw: bytes, *, filename: str, declared_media_type: str | None = None,
              now: datetime | None = None) -> Observation:
    """Turn inbound bytes into an Observation. Never raises: failures become diagnostics."""
    raw = bytes(raw or b"")
    sha = hashlib.sha256(raw).hexdigest()
    when = now or utcnow()
    try:
        return _normalise(raw, filename, declared_media_type, when, sha)
    except Exception as exc:  # last resort: keep everything as evidence, serve nothing unvetted
        text = raw[:MAX_BYTES].decode("utf-8", "replace")
        return Observation(
            id=observation_id(filename, sha), source_name=filename, media_type="text/plain", sha256=sha,
            size=len(raw), received_at=when, encoding="utf-8",
            visible_text="[this item could not be normalised; its content is held by the habitat as evidence]",
            quarantined=[QuarantinedSegment(id="q1", reason="perception:unprocessed", location="whole document",
                                            text=text, length=len(text))],
            diagnostics=[Diagnostic(id="d1", code="perception.error", severity="error", location="whole document",
                                    message=f"Normalisation failed ({exc.__class__.__name__}); content withheld.")],
        )


def _normalise(raw: bytes, filename: str, declared: str | None, now: datetime, sha: str) -> Observation:
    b = Builder()
    size = len(raw)
    media = detect_media_type(raw, filename, declared)
    if size > MAX_BYTES:
        b.diag("input.too_large", "whole document",
               f"Item is {size} bytes; only the first {MAX_BYTES} bytes were processed.", order=-1)
        raw = raw[:MAX_BYTES]

    structured: dict[str, Any] | None = None
    links: list[str] = []
    encoding = "utf-8"

    if media == "message/rfc822":
        visible, structured, links, encoding, hidden = normalise_email(raw, b)
        blob = _norm_ws(visible)
        for reason, location, text in hidden:
            if _norm_ws(text) not in blob:
                b.quarantine(reason, location, text, order=0.5)
        visible = protect(visible, b, where="visible line", order_base=100_000)
    else:
        text, encoding = decode(raw, declared_charset(raw, media), b, where="document", order=-1)
        if media == "text/html":
            visible, cands, links, structured = extract_html(text)
            blob = _norm_ws(visible)
            for c in cands:
                if _norm_ws(c.text) not in blob:
                    b.quarantine(c.reason, c.location, c.text, order=c.line)
            visible = protect(visible, b, where="visible line", order_base=100_000)
            scan_dates(visible, b, where="visible line")
            check_invoice(visible, b, where="visible line")
            check_tables(structured.get("tables") or [], b)
        elif media == "text/csv":
            structured = normalise_csv(text, b)
            visible = protect(text, b)
        elif media == "application/json":
            structured = normalise_json(text, b, now)
            visible = protect(text, b)
        else:
            if looks_like_transcript(text):
                text, structured = parse_transcript(text, b)
            visible = protect(text, b)
            scan_dates(visible, b)
            check_invoice(visible, b)
        if media != "text/html":
            for u in _URL.findall(visible):
                u = u.rstrip(".,;:!?")
                if u not in links:
                    links.append(u)

    structured = apply_replacements(structured, b.replacements)
    segments, diagnostics, idmap = b.finish()
    visible = resolve(visible, idmap).strip() or "[no visible text]"
    structured = resolve(structured, idmap)
    return Observation(
        id=observation_id(filename, sha), source_name=filename, media_type=media, sha256=sha, size=size,
        received_at=now, encoding=encoding, visible_text=visible, structured=structured, links=links,
        quarantined=segments, diagnostics=diagnostics,
    )
