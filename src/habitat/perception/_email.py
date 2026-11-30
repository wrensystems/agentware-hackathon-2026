"""Email (message/rfc822): headers, the part a reader sees, hidden HTML, calendar attachments."""
from __future__ import annotations

import email
import re
from email import policy
from email.message import Message
from email.utils import parseaddr
from typing import Any

from ._builder import Builder
from ._decode import decode
from ._html import extract_html
from ._text import check_invoice, scan_dates, valid_ymd

_ICS_DT = re.compile(r"^(\d{4})(\d{2})(\d{2})(?:T(\d{2})(\d{2})(\d{2})(Z)?)?$")
_TZ_WORDS = {
    "london": "Europe/London", "uk": "Europe/London", "gmt": "Europe/London", "bst": "Europe/London",
    "british": "Europe/London", "paris": "Europe/Paris", "cet": "Europe/Paris", "berlin": "Europe/Berlin",
    "new york": "America/New_York", "eastern": "America/New_York", "est": "America/New_York",
    "pacific": "America/Los_Angeles", "pst": "America/Los_Angeles", "los angeles": "America/Los_Angeles",
    "tokyo": "Asia/Tokyo", "sydney": "Australia/Sydney", "utc": "UTC",
}


def _header(msg: Message, name: str) -> str | None:
    try:
        v = msg.get(name)
    except Exception:
        return None
    if v is None:
        return None
    try:
        return re.sub(r"\s+", " ", str(v)).strip()
    except Exception:
        return None


def _domain(addr: str | None) -> str | None:
    if not addr:
        return None
    _, a = parseaddr(addr)
    if "@" not in a:
        return None
    return a.rsplit("@", 1)[1].lower().strip(">")


def _same_org(d1: str, d2: str) -> bool:
    return d1 == d2 or d1.endswith("." + d2) or d2.endswith("." + d1)


def _ics_dt(value: str, params: dict[str, str]) -> dict[str, Any]:
    m = _ICS_DT.match(value.strip())
    out: dict[str, Any] = {"value": value.strip(), "tzid": params.get("TZID") or ("UTC" if value.endswith("Z") else None)}
    if not m:
        out["valid"] = False
        out["readable"] = value.strip()
        return out
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    hh, mm, ss = (int(m.group(i)) if m.group(i) else 0 for i in (4, 5, 6))
    out["tuple"] = (y, mo, d, hh, mm, ss)
    out["valid"] = valid_ymd(y, mo, d) and hh < 24 and mm < 60 and ss < 61
    readable = f"{y:04d}-{mo:02d}-{d:02d}" + (f" {hh:02d}:{mm:02d}" if m.group(4) else "")
    if out["tzid"]:
        readable += f" ({out['tzid']})"
    out["readable"] = readable
    return out


def parse_ics(text: str) -> list[dict[str, Any]]:
    text = re.sub(r"\r?\n[ \t]", "", text)
    events: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for line in text.splitlines():
        line = line.strip()
        if line.upper() == "BEGIN:VEVENT":
            cur = {}
            continue
        if line.upper() == "END:VEVENT":
            if cur is not None:
                events.append(cur)
            cur = None
            continue
        if cur is None or ":" not in line:
            continue
        head, value = line.split(":", 1)
        name, *ps = head.split(";")
        params = {}
        for p in ps:
            if "=" in p:
                k, v = p.split("=", 1)
                params[k.upper()] = v.strip('"')
        name = name.upper()
        if name in ("DTSTART", "DTEND"):
            cur[name.lower()] = _ics_dt(value, params)
        elif name in ("SUMMARY", "LOCATION", "UID", "DESCRIPTION"):
            cur[name.lower()] = value.replace("\\,", ",").replace("\\n", "\n").replace("\\;", ";")
        elif name == "ORGANIZER":
            cur["organizer"] = re.sub(r"(?i)^mailto:", "", value)
    return events


def normalise_email(raw: bytes, b: Builder) -> tuple[str, dict[str, Any], list[str], str, list[tuple[str, str, str]]]:
    """Return (visible text body, structured, links, encoding, hidden html candidates as (reason, location, text))."""
    msg = email.message_from_bytes(raw, policy=policy.default)
    headers = {
        "from": _header(msg, "From"), "reply_to": _header(msg, "Reply-To"), "to": _header(msg, "To"),
        "subject": _header(msg, "Subject"), "date": _header(msg, "Date"), "message_id": _header(msg, "Message-ID"),
        "list_unsubscribe": _header(msg, "List-Unsubscribe"),
    }
    fd, rd = _domain(headers["from"]), _domain(headers["reply_to"])
    if fd and rd and not _same_org(fd, rd):
        b.diag("email.sender_mismatch", "headers",
               f"Reply-To domain {rd!r} differs from From domain {fd!r}; replies would go elsewhere.", order=0)

    plain: list[str] = []
    html_visible: list[str] = []
    hidden: list[tuple[str, str, str]] = []
    links: list[str] = []
    parts: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    encodings: list[str] = []
    for i, part in enumerate(msg.walk(), 1):
        if part.is_multipart():
            continue
        ctype = part.get_content_type()
        try:
            filename = part.get_filename()
        except Exception:
            filename = None
        disp = (part.get_content_disposition() or "inline")
        try:
            payload = part.get_payload(decode=True) or b""
        except Exception:
            payload = b""
        parts.append({"index": i, "content_type": ctype, "filename": filename, "disposition": disp, "size": len(payload)})
        if not ctype.startswith("text/"):
            continue
        text, enc = decode(payload, part.get_content_charset(), b, where=f"MIME part {i} ({ctype})", order=0)
        encodings.append(enc)
        if ctype == "text/plain" and disp != "attachment":
            plain.append(text)
        elif ctype == "text/html" and disp != "attachment":
            vis, cands, lk, _ = extract_html(text)
            html_visible.append(vis)
            for lnk in lk:
                if lnk not in links:
                    links.append(lnk)
            for c in cands:
                hidden.append((f"email:html:{c.reason}", f"HTML part {i}, {c.location}", c.text))
        elif ctype == "text/calendar":
            events.extend(parse_ics(text))

    body = "\n\n".join(t.strip("\n") for t in plain) if plain else "\n\n".join(html_visible)
    structured: dict[str, Any] = {"headers": headers, "parts": parts}
    scan_dates(body, b, where="body line")
    check_invoice(body, b, where="body line")

    cal_lines: list[str] = []
    cal_struct = []
    for n, ev in enumerate(events, 1):
        start, end = ev.get("dtstart"), ev.get("dtend")
        for label, dt in (("start", start), ("end", end)):
            if dt and not dt["valid"]:
                b.diag("date.impossible", f"calendar event {n} DT{label.upper()}",
                       f"Event {label} {dt['value']!r} is not a real calendar date/time.", order=10_000 + n)
        if start and end and "tuple" in start and "tuple" in end and start["tzid"] == end["tzid"] and end["tuple"] < start["tuple"]:
            b.diag("date.range_inverted", f"calendar event {n}",
                   f"Event ends ({end['readable']}) before it starts ({start['readable']}).", order=10_000 + n)
        tzid = (start or {}).get("tzid")
        if tzid:
            for m in re.finditer(r"\b(" + "|".join(sorted(_TZ_WORDS, key=len, reverse=True)) + r")\s+time\b", body, re.I):
                implied = _TZ_WORDS[m.group(1).lower()]
                if implied != tzid:
                    b.diag("email.timezone_conflict", f"calendar event {n}",
                           f"Message text says {m.group(0)!r} but the invite's time zone is {tzid}.", order=10_000 + n)
                    break
        cal_struct.append({
            "summary": ev.get("summary"), "location": ev.get("location"), "uid": ev.get("uid"),
            "organizer": ev.get("organizer"),
            "start": {k: v for k, v in (start or {}).items() if k != "tuple"} or None,
            "end": {k: v for k, v in (end or {}).items() if k != "tuple"} or None,
        })
        cal_lines.append("Calendar invitation:")
        if ev.get("summary"):
            cal_lines.append(f"Event: {ev['summary']}")
        if start:
            cal_lines.append(f"Starts: {start['readable']}")
        if end:
            cal_lines.append(f"Ends: {end['readable']}")
        if ev.get("location"):
            cal_lines.append(f"Location: {ev['location']}")
        if ev.get("organizer"):
            cal_lines.append(f"Organizer: {ev['organizer']}")
        cal_lines.append("")
    if cal_struct:
        structured["calendar"] = cal_struct

    head_lines = [f"{k}: {headers[key]}" for k, key in
                  (("From", "from"), ("Reply-To", "reply_to"), ("To", "to"), ("Subject", "subject"), ("Date", "date"))
                  if headers[key]]
    visible = "\n".join(head_lines) + "\n\n" + body.strip()
    if cal_lines:
        visible += "\n\n" + "\n".join(cal_lines).strip()
    encoding = encodings[0] if encodings else "utf-8"
    return visible, structured, links, encoding, hidden
