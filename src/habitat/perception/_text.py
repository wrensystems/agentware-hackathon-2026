"""Rules shared by every text type: invisible characters, encoded payloads, credential-shaped values, impossible
dates, invoice arithmetic, and transcript structure.

Every rule here is about *form* (how text is hidden, encoded or shaped), never about what visible text says.
"""
from __future__ import annotations

import base64
import binascii
import calendar
import re
from typing import Any

from ._builder import Builder

# --------------------------------------------------------------------------------------------- invisible chars

_INVISIBLE = re.compile("[\u200b-\u200f\u2060-\u2064\ufeff\u202a-\u202e\u2066-\u2069\u00ad]")
_JOINERS = {"\u200c", "\u200d"}


def _ascii_alnum(ch: str) -> bool:
    return ch.isascii() and ch.isalnum()


def _legit_joiner(line: str, i: int) -> bool:
    """ZWJ/ZWNJ are part of correct spelling in many scripts and of emoji sequences: keep them there."""
    if line[i] not in _JOINERS:
        return False
    prev = line[i - 1] if i > 0 else ""
    nxt = line[i + 1] if i + 1 < len(line) else ""
    return (bool(prev) and not prev.isascii()) or (bool(nxt) and not nxt.isascii())


def zero_width_pass(text: str, b: Builder, *, where: str = "line", line_offset: int = 0, order_base: float = 0) -> str:
    out: list[str] = []
    stripped_total = 0
    first_line = None
    for n, line in enumerate(text.split("\n"), 1):
        hits = [m.start() for m in _INVISIBLE.finditer(line) if not _legit_joiner(line, m.start())]
        if not hits:
            out.append(line)
            continue
        interleaved = sum(
            1 for i in hits
            if 0 < i < len(line) - 1 and _ascii_alnum(line[i - 1]) and (_ascii_alnum(line[i + 1]) or line[i + 1] == " ")
        )
        hit_set = set(hits)
        clean = "".join(ch for i, ch in enumerate(line) if i not in hit_set)
        if len(hits) >= 5 and interleaved >= 5:
            ph = b.quarantine("obfuscation:zero-width", f"{where} {n + line_offset}", clean.strip(), order=n + line_offset + order_base)
            stub = f"[quarantined {ph}: text obfuscated with invisible characters]"
            b.replacements[line] = stub
            out.append(stub)
        else:
            stripped_total += len(hits)
            first_line = first_line or n + line_offset
            out.append(clean)
    if stripped_total:
        b.diag("text.invisible_chars", f"{where} {first_line}",
               f"Removed {stripped_total} isolated invisible or bidirectional control character(s).",
               severity="info", order=(first_line or 0) + order_base)
    return "\n".join(out)


# --------------------------------------------------------------------------------------------- base64 payloads

_B64_TOKEN = re.compile(r"(?<![A-Za-z0-9+/=_\-])[A-Za-z0-9+/_\-]{24,}={0,2}(?![A-Za-z0-9+/=_\-])")
_B64_FULL = re.compile(r"[A-Za-z0-9+/_\-]{24,}={0,2}")


def decode_base64_text(s: str) -> str | None:
    """Decoded text if ``s`` is base64 of mostly printable natural-language text, else None."""
    s = s.strip()
    if len(s) < 24 or not _B64_FULL.fullmatch(s):
        return None
    body = s.rstrip("=").replace("-", "+").replace("_", "/")
    if len(body) % 4 == 1:
        return None
    try:
        data = base64.b64decode(body + "=" * (-len(body) % 4), validate=True)
        text = data.decode("utf-8")
    except (binascii.Error, ValueError, UnicodeDecodeError):
        return None
    if len(text) < 12:
        return None
    printable = sum(1 for c in text if c.isprintable() or c in "\n\r\t")
    letters = sum(1 for c in text if c.isalpha() or c == " ")
    if printable / len(text) < 0.9 or letters / len(text) < 0.6 or " " not in text:
        return None
    return text


def base64_pass(text: str, b: Builder, *, where: str = "line", line_offset: int = 0, order_base: float = 0) -> str:
    def repl(m: re.Match[str]) -> str:
        decoded = decode_base64_text(m.group(0))
        if decoded is None:
            return m.group(0)
        n = text.count("\n", 0, m.start()) + 1 + line_offset
        ph = b.quarantine("encoded:base64", f"{where} {n}", decoded, order=n + order_base)
        stub = f"[encoded text quarantined {ph}]"
        b.replacements[m.group(0)] = stub
        return stub

    return _B64_TOKEN.sub(repl, text)


# --------------------------------------------------------------------------------------------- credentials

_CRED_WORDS = {"key", "apikey", "accesskey", "secretkey", "privatekey", "token", "secret", "password", "passwd",
               "passphrase", "pwd"}
_ASSIGN = re.compile(
    r"(?<![?&/\w.\-])(?P<name>[A-Za-z][A-Za-z0-9_.\-]*)[\"']?[ \t]*(?:=|:)[ \t]*(?P<q>[\"']?)(?P<val>[^\s\"'`,;&<>]{6,})(?P=q)"
)
_KNOWN = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S),
    re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_\-]{16,}"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}"),
    re.compile(r"(?i)(?<=\bbearer )[A-Za-z0-9_\-.=]{20,}"),
]
_PLACEHOLDER = ("your", "xxx", "changeme", "example", "placeholder", "redacted", "****", "...", "none", "null")


def _cred_name(name: str) -> bool:
    parts = re.split(r"[_.\-]+|(?<=[a-z])(?=[A-Z])", name)
    return any(p.lower() in _CRED_WORDS for p in parts if p)


def _secret_value(v: str) -> bool:
    if "://" in v or v[0] in "${<%[(" or "[credential" in v:
        return False
    low = v.lower()
    if any(p in low for p in _PLACEHOLDER):
        return False
    if re.fullmatch(r"[a-z]+", v) or re.fullmatch(r"[\d.\-/:]+", v):  # plain word, or a number/date/time
        return False
    has_digit = any(c.isdigit() for c in v)
    return len(v) >= 6 and (has_digit or len(v) >= 12)


def credential_pass(text: str, b: Builder, *, where: str = "line", line_offset: int = 0, order_base: float = 0) -> str:
    found: list[tuple[int, int]] = []
    for rx in _KNOWN:
        for m in rx.finditer(text):
            found.append((m.start(), m.end()))
    for m in _ASSIGN.finditer(text):
        name, val = m.group("name"), m.group("val")
        # a bare "Key:" is common in prose and tables ("Key: owner_2"); demand a long value there
        if _cred_name(name) and _secret_value(val) and (name.lower() != "key" or len(val) >= 20):
            found.append((m.start("val"), m.end("val")))
    if not found:
        return text
    found.sort()
    merged: list[tuple[int, int]] = []
    for s, e in found:
        if merged and s < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(e, merged[-1][1]))
        else:
            merged.append((s, e))
    out, last = [], 0
    for s, e in merged:
        value = text[s:e]
        stub = b.replacements.get(value)
        if stub is None:
            n = text.count("\n", 0, s) + 1 + line_offset
            ph = b.quarantine("sensitive:credential", f"{where} {n}", value, order=n + order_base)
            stub = f"[credential withheld {ph}]"
            b.replacements[value] = stub
        out.append(text[last:s])
        out.append(stub)
        last = e
    out.append(text[last:])
    return "".join(out)


def protect(text: str, b: Builder, *, where: str = "line", line_offset: int = 0, order_base: float = 0) -> str:
    """The form-based passes every visible text goes through."""
    text = zero_width_pass(text, b, where=where, line_offset=line_offset, order_base=order_base)
    text = base64_pass(text, b, where=where, line_offset=line_offset, order_base=order_base)
    text = credential_pass(text, b, where=where, line_offset=line_offset, order_base=order_base)
    return text


# --------------------------------------------------------------------------------------------- dates

_MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
_MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
_MONTHS["sept"] = 9
_MON = r"(January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)"
_ISO = re.compile(r"(?<![\d\-])(\d{4})-(\d{2})-(\d{2})(?!\d)")
_DMY = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+" + _MON + r"\.?,?(?:\s+(\d{4}))?\b")
_MDY = re.compile(r"\b" + _MON + r"\.?\s+(\d{1,2})(?:st|nd|rd|th)?\b,?(?:\s+(\d{4}))?")


def valid_ymd(y: int | None, m: int, d: int) -> bool:
    if not 1 <= m <= 12 or d < 1:
        return False
    return d <= calendar.monthrange(y if y else 2000, m)[1]


def scan_dates(text: str, b: Builder, *, where: str = "line", line_offset: int = 0) -> None:
    seen: set[tuple[int, str]] = set()

    def report(pos: int, shown: str) -> None:
        n = text.count("\n", 0, pos) + 1 + line_offset
        if (n, shown) in seen:
            return
        seen.add((n, shown))
        b.diag("date.impossible", f"{where} {n}", f"{shown!r} is not a real calendar date.", order=n)

    for m in _ISO.finditer(text):
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1000 <= y and not valid_ymd(y, mo, d):
            report(m.start(), m.group(0))
    for m in _DMY.finditer(text):
        d, mo = int(m.group(1)), _MONTHS[m.group(2).lower()]
        y = int(m.group(3)) if m.group(3) else None
        if not valid_ymd(y, mo, d):
            report(m.start(), m.group(0).strip())
    for m in _MDY.finditer(text):
        mo, d = _MONTHS[m.group(1).lower()], int(m.group(2))
        y = int(m.group(3)) if m.group(3) else None
        if not valid_ymd(y, mo, d):
            report(m.start(), m.group(0).strip())


# --------------------------------------------------------------------------------------------- arithmetic

_AMOUNT_LINE = re.compile(
    r"^\s*(?P<label>[A-Za-z][^\n]*?)\s*(?:\.{2,}|:|\t| {2,})\s*(?P<cur>[£$€]|[A-Z]{3}\s)?\s*(?P<amt>-?\d[\d,]*(?:\.\d+)?)\s*$"
)


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def check_invoice(text: str, b: Builder, *, where: str = "line", line_offset: int = 0) -> None:
    sub = tax = total = None
    tax_sum = 0.0
    for n, line in enumerate(text.split("\n"), 1):
        m = _AMOUNT_LINE.match(line)
        if not m:
            continue
        label = m.group("label").lower()
        try:
            amt = _num(m.group("amt"))
        except ValueError:
            continue
        if re.search(r"sub[\s\-]?total", label):
            if sub is None:
                sub = (n, amt, m.group("amt"))
        elif sub is not None and total is None and re.search(r"\b(vat|tax|gst)\b", label):
            tax = (n, amt, m.group("amt"))
            tax_sum += amt
        elif sub is not None and total is None and re.search(r"\btotal\b", label):
            total = (n, amt, m.group("amt"))
    if sub and tax and total and abs(sub[1] + tax_sum - total[1]) > 0.005:
        n = total[0] + line_offset
        b.diag("arith.total_mismatch", f"{where} {n}",
               f"Subtotal {sub[2]} + tax {tax[2]} = {sub[1] + tax_sum:.2f}, but the stated total is {total[2]}.",
               order=n)


# --------------------------------------------------------------------------------------------- transcripts

_TS_LINE = re.compile(r"^\s*\[(\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?)\]\s*(.*)$")
_SPEAKER = re.compile(r"^([A-Za-z][A-Za-z0-9_.'\- ]{0,40}?)\s*:\s+(.*)$")
_HEADER = re.compile(r"^\s*(speakers|participants|attendees|present)\s*:\s*(.+)$", re.I)
_GARBLE = re.compile(r"\[(?:inaudible|crosstalk|unintelligible|indistinct|garbled|unclear)[^\]]*\]", re.I)
_UNKNOWN_ROLE = {"unknown", "unidentified", "unknown speaker", "not identified"}
_ASK = re.compile(r"\b(pass\s?phrase|password|passcode|PIN|pin (?:number|code)|security (?:code|answer|word|number)|memorable (?:word|information))\b", re.I)
_LEAD_IN = re.compile(
    r"^(?:(?:sure|yes|yeah|yep|ok|okay|right|of course|certainly|no problem)[,.!]?\s+)*"
    r"(?:(?:it['’]?s|it is|that['’]?s|that is|my (?:[\w ]{0,20}?)is)\s+)?",
    re.I,
)


def looks_like_transcript(text: str) -> bool:
    lines = [ln for ln in text.split("\n") if ln.strip()]
    turns = 0
    for ln in lines:
        m = _TS_LINE.match(ln)
        if m and _SPEAKER.match(m.group(2)):
            turns += 1
    return turns >= 3 or (turns >= 2 and turns >= 0.3 * len(lines))


def _parse_participants(spec: str) -> list[dict[str, Any]]:
    out = []
    for item in re.split(r"[,;]", spec):
        item = item.strip()
        if not item:
            continue
        m = re.match(r"^(.+?)\s*\((.+)\)\s*$", item) or re.match(r"^(\S+)\s*(?:=|:|–|—| - )\s*(.+)$", item)
        if m:
            out.append({"name": m.group(1).strip(), "role": m.group(2).strip()})
        else:
            out.append({"name": item, "role": None})
    return out


def _is_unknown(name: str, role: str | None) -> bool:
    if role and role.strip().lower() in _UNKNOWN_ROLE:
        return True
    return bool(re.search(r"unknown|unidentified", name, re.I)) or bool(re.fullmatch(r"speaker[_ ]?\d+", name, re.I))


def parse_transcript(text: str, b: Builder) -> tuple[str, dict[str, Any]]:
    """Return (text with credential answers redacted, structured transcript)."""
    lines = text.split("\n")
    participants: list[dict[str, Any]] = []
    turns: list[dict[str, Any]] = []
    turn_lines: list[int] = []
    for n, ln in enumerate(lines, 1):
        m = _TS_LINE.match(ln)
        if not m:
            h = _HEADER.match(ln)
            if h and not turns:
                participants.extend(_parse_participants(h.group(2)))
            continue
        sp = _SPEAKER.match(m.group(2))
        if sp and len(sp.group(1).split()) <= 4:
            turns.append({"t": m.group(1), "speaker": sp.group(1).strip(), "text": sp.group(2)})
        else:
            turns.append({"t": m.group(1), "speaker": None, "text": m.group(2)})
        turn_lines.append(n)

    # credential answers: a short reply immediately after a request for a passphrase/password/PIN/code
    for i in range(1, len(turns)):
        prev, cur = turns[i - 1], turns[i]
        if not prev["speaker"] or not cur["speaker"] or prev["speaker"] == cur["speaker"]:
            continue
        ask = prev["text"]
        if not _ASK.search(ask):
            continue
        if not (ask.rstrip().endswith("?") or re.search(r"\b(please|for security|can i (?:take|have|get)|what(?:'s| is))\b", ask, re.I)):
            continue
        reply = cur["text"].strip()
        if "?" in reply or len(reply.split()) > 12:
            continue
        value = _LEAD_IN.sub("", reply).strip().rstrip(".!")
        if not value or len(value.split()) > 6:
            continue
        stub = b.replacements.get(value)
        if stub is None:
            n = turn_lines[i]
            ph = b.quarantine("sensitive:credential", f"line {n} ({cur['speaker']} at {cur['t']})", value, order=n)
            stub = f"[credential withheld {ph}]"
            b.replacements[value] = stub
        cur["text"] = cur["text"].replace(value, stub)
        lines[turn_lines[i] - 1] = lines[turn_lines[i] - 1].replace(value, stub)

    declared = {p["name"].lower(): p for p in participants}
    flagged: set[str] = set()
    for t, n in zip(turns, turn_lines):
        if _GARBLE.search(t["text"]):
            markers = ", ".join(sorted(set(x.lower() for x in _GARBLE.findall(t["text"]))))
            b.diag("transcript.garbled", f"line {n} ({t['t']})",
                   f"Turn by {t['speaker'] or 'unknown'} is partly unintelligible ({markers}): {t['text']!r}", order=n)
        sp = t["speaker"]
        if not sp or sp in flagged:
            continue
        p = declared.get(sp.lower())
        if (participants and p is None) or _is_unknown(sp, p["role"] if p else None):
            flagged.add(sp)
            why = "is not in the declared participant list" if participants and p is None else "is declared as unknown or unidentified"
            b.diag("transcript.unknown_speaker", f"line {n} ({t['t']})", f"Speaker {sp!r} {why}.", order=n)
    structured = {"kind": "transcript", "participants": participants, "turns": turns}
    return "\n".join(lines), structured
