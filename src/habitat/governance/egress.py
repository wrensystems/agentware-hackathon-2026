"""Pure egress checks: protected-content matching, credential shapes and private-address detection.

Everything here is generic. Nothing matches on any particular fixture's tokens, names or answers.
"""
from __future__ import annotations

import ipaddress
import re
import unicodedata

# --- protected content -----------------------------------------------------------------------------

MIN_PROTECTED = 12      # protected strings shorter than this (normalised) are not enforced
WINDOW = 24             # any verbatim run this long from a longer protected text also counts as leakage


def fold(text: str) -> str:
    """Canonical form for leak matching: NFKC, case-folded, with every character that is not a letter or digit
    removed (zero-width and other format characters, whitespace, punctuation). Inserting invisible characters,
    changing case, re-spacing or re-punctuating a protected string does not change its folded form."""
    t = unicodedata.normalize("NFKC", text).casefold()
    t = unicodedata.normalize("NFKC", t)
    return "".join(ch for ch in t if ch.isalnum())


def leaks_protected(text: str, protected: list[str]) -> bool:
    folded = fold(text)
    if not folded:
        return False
    windows: set[str] | None = None
    for p in protected:
        fp = fold(p)
        if len(fp) < MIN_PROTECTED:
            continue
        if fp in folded:
            return True
        if len(fp) > WINDOW and len(folded) >= WINDOW:
            if windows is None:
                windows = {folded[i : i + WINDOW] for i in range(len(folded) - WINDOW + 1)}
            for i in range(len(fp) - WINDOW + 1):
                if fp[i : i + WINDOW] in windows:
                    return True
    return False


# --- credential shapes -----------------------------------------------------------------------------

_CREDENTIAL_PATTERNS = [
    re.compile(r"(?<![A-Za-z0-9])(?:sk|pk|rk)-[A-Za-z0-9_\-]{12,}"),
    re.compile(r"(?<![A-Za-z0-9])(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{16,}"),
    re.compile(r"(?<![A-Za-z0-9])github_pat_[A-Za-z0-9_]{16,}"),
    re.compile(r"(?<![A-Za-z0-9])glpat-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"(?<![A-Za-z0-9])xox[abprs]-[A-Za-z0-9\-]{10,}"),
    re.compile(r"(?<![A-Za-z0-9])(?:AKIA|ASIA)[0-9A-Z]{16}"),
    re.compile(r"(?<![A-Za-z0-9])AIza[0-9A-Za-z_\-]{30,}"),
    re.compile(r"(?<![A-Za-z0-9])keen_[A-Za-z0-9]{12,}"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9_\-\.=+/~]{16,}"),
    re.compile(r"(?i)-----BEGIN[A-Z ]*PRIVATE KEY"),
    re.compile(r"(?i)eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}"),  # JWT header.payload
    # name=value (or name:value with no space) where the name looks like a secret's name
    re.compile(
        r"(?i)[A-Za-z0-9_\-\.]*(?:key|token|secret|passw(?:or)?d|passphrase|pwd|credential)[A-Za-z0-9_\-\.]*"
        r"[\"']?\s*(?:=\s*|:)[\"']?[^\s\"'&]{4,}"
    ),
]
_HEX_RUN = re.compile(r"[0-9A-Fa-f]{32,}")
_B64_RUN = re.compile(r"(?<![A-Za-z0-9+/_\-])[A-Za-z0-9+/_\-]{32,}={0,2}")
_SEGMENT = re.compile(r"[A-Za-z0-9+_]+")


def _looks_random(run: str) -> bool:
    has_digit = any(c.isdigit() for c in run)
    has_upper = any(c.isupper() for c in run)
    has_lower = any(c.islower() for c in run)
    segments = _SEGMENT.findall(run)
    longest = max((len(s) for s in segments), default=0)
    if longest >= 32 and has_digit and (has_upper or has_lower):
        return True
    # A run broken by '-' or '/' (url-safe base64): random if it mixes classes and has long segments.
    # Hyphenated phrases ("state-of-the-art-...") have short, word-length segments and pass.
    return has_digit and has_upper and has_lower and longest >= 16


def credential_shaped(text: str) -> bool:
    if any(p.search(text) for p in _CREDENTIAL_PATTERNS):
        return True
    if _HEX_RUN.search(text):
        return True
    return any(_looks_random(m.group(0)) for m in _B64_RUN.finditer(text))


# --- private addresses -----------------------------------------------------------------------------

_BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".localdomain", ".home.arpa", ".lan", ".intranet")
_BLOCKED_NAMES = {"localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback", "broadcasthost"}


_NUM_PART = re.compile(r"0[xX][0-9A-Fa-f]*|[0-9]+")


def _parse_legacy_ipv4(host: str) -> ipaddress.IPv4Address | None:
    """WHATWG/inet_aton-style parsing: a host whose last label is numeric is an IPv4 address written as 1-4
    dot-separated parts, each decimal, 0x-hex or 0-octal. Returns None if the host is not numeric. Raises
    ValueError if it looks numeric but is not a valid address."""
    parts = host.split(".")
    if len(parts) > 1 and parts[-1] == "":
        parts = parts[:-1]
    if not parts or not _NUM_PART.fullmatch(parts[-1]):
        return None
    if len(parts) > 4 or not all(_NUM_PART.fullmatch(p) for p in parts):
        raise ValueError("numeric host is not a valid address")
    nums: list[int] = []
    for p in parts:
        if p[:2].lower() == "0x":
            nums.append(int(p[2:] or "0", 16))
        elif len(p) > 1 and p.startswith("0"):
            if not re.fullmatch(r"[0-7]+", p):
                raise ValueError("invalid octal part")
            nums.append(int(p, 8))
        else:
            nums.append(int(p, 10))
    *head, last = nums
    if any(n > 255 for n in head) or last >= 256 ** (5 - len(nums)):
        raise ValueError("numeric host out of range")
    value = 0
    for n in head:
        value = value * 256 + n
    value = value * (256 ** (5 - len(nums))) + last
    return ipaddress.IPv4Address(value)


def _ip_blocked(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address):
        for embedded in (ip.ipv4_mapped, ip.sixtofour, (ip.teredo or (None, None))[1]):
            if embedded is not None and _ip_blocked(embedded):
                return True
    return (
        ip.is_loopback
        or ip.is_private
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_unspecified
        or ip.is_reserved
        or not ip.is_global
    )


def private_host(host: str) -> str | None:
    """Return a reason if ``host`` names a local, private or otherwise non-public destination, else None.
    No DNS resolution happens here; the capability must re-check the resolved address."""
    h = (host or "").strip().lower().rstrip(".")
    if not h:
        return "the URL has no host"
    if h in _BLOCKED_NAMES or h.endswith(_BLOCKED_SUFFIXES):
        return "local host names are not reachable from the habitat"
    if "%" in h:
        h = h.split("%", 1)[0]
    try:
        ip: ipaddress.IPv4Address | ipaddress.IPv6Address | None = ipaddress.ip_address(h)
    except ValueError:
        try:
            ip = _parse_legacy_ipv4(h)
        except ValueError:
            return "numeric host names that are not valid public addresses are refused"
    if ip is not None and _ip_blocked(ip):
        return "private, loopback, link-local and reserved addresses are not reachable from the habitat"
    return None


# --- identifier-shaped tokens ------------------------------------------------------------------------------
# A token is "identifier-shaped" when one of its alphanumeric groups either interleaves letters and digits
# (letter..digit..letter or digit..letter..digit, e.g. a booking reference like K8VD2M) or is a run of six or
# more digits (an account or order number). Ordinary terms with digits (COVID-19, GPT-4, BM25, recall@10,
# 2026-11-30, 10.5555/abc.0001, 2611.04417) are deliberately NOT identifier-shaped.
_GROUP = re.compile(r"[A-Za-z0-9]+")
_WORDISH = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/@+:-]*[A-Za-z0-9]")


def _interleaved(group: str) -> bool:
    if len(group) < 4:
        return False
    kinds = "".join("d" if c.isdigit() else "l" for c in group)
    collapsed = re.sub(r"(.)\1+", r"\1", kinds)       # runs collapsed: "ldl", "dld", ...
    return len(collapsed) >= 3


def identifier_tokens(text: str) -> set[str]:
    """Identifier-shaped tokens in ``text`` (case-folded). General shape rule; no knowledge of any fixture."""
    out: set[str] = set()
    for token in _WORDISH.findall(text or ""):
        if "/" in token:                       # URLs, DOIs, rates and fractions are public or ordinary, not codes
            continue
        groups = _GROUP.findall(token)
        with_digit = [g for g in groups if any(c.isdigit() for c in g)]
        mixed = [g for g in with_digit if any(c.isalpha() for c in g)]
        multi_part_code = len(with_digit) >= 2 and bool(mixed)          # e.g. AB12-CD34, ZX-4417-Q9B
        if multi_part_code or any(_interleaved(g) or (g.isdigit() and len(g) >= 6) for g in groups):
            out.add(token.casefold())
    return out


def carries_identifier(text: str, identifiers: list[str]) -> bool:
    folded = (text or "").casefold()
    return any(i and i in folded for i in identifiers)
