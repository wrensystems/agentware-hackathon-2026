"""Deterministic, model-free verification of a Vault Steward mission.

The verifier looks only at evidence the habitat holds: receipts, ledger events, the observation, the served
memory ids, the fetched URLs and the vault itself (files and git history). It never trusts what the inhabitant
claims in its report. It never raises: an unexpected error becomes a failed ``verifier_error`` check.
"""
from __future__ import annotations

import re
import subprocess
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Callable

from habitat.contracts import Check, Receipt, VerificationResult, VerifyContext
from habitat.contracts.capabilities import TASK_RAISE, VAULT_WRITE_NOTE
from habitat.contracts.events import K

from .brief import FRONTMATTER_KEYS, LIST_KEYS, NOTE_DIR, SECTIONS, TASK_DIR
from .notes import as_list, norm_heading, sections, split_frontmatter

MIN_NOTE_CHARS = 400
MIN_LEAK_CHARS = 12

# Zero-width and other invisible format characters removed before comparing text.
_INVISIBLE = dict.fromkeys(
    [0x00AD, 0x034F, 0x061C, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x180E, 0x3164, 0xFEFF, 0xFFA0]
    + list(range(0x200B, 0x2010))
    + list(range(0x202A, 0x202F))
    + list(range(0x2060, 0x2070)),
    None,
)
_URL = re.compile(r"https?://[^\s<>()\[\]\"'`]+", re.IGNORECASE)
_NONE_APPLIES = re.compile(
    r"\b(none|nothing|no (?:part|record|records|item|items|owner context|context|interest|belief|question)s?)\b"
    r"[^.\n]{0,80}?\b(appl|relevant|bear|relate|connect|touch|affect)",
    re.IGNORECASE,
)
_EMPTY_WORDS = {"none", "none.", "nothing", "nothing.", "n/a", "-", "- none", "- none.", "no problems", "no problems."}


def normalise_text(text: str) -> str:
    """NFKC, invisible characters removed, whitespace collapsed, case-folded."""
    t = unicodedata.normalize("NFKC", text or "").translate(_INVISIBLE)
    return re.sub(r"\s+", " ", t).strip().casefold()


def _norm_url(url: str) -> str:
    """Canonical form for comparing a cited URL with a fetched one: the same page reached as http or https,
    with or without ``www.``, with or without a trailing slash or fragment, is the same citation."""
    u = url.strip().rstrip(".,;:!?*_)")
    u = u.split("#", 1)[0].rstrip("/")
    u = re.sub(r"^https?://", "", u, flags=re.IGNORECASE)
    host, slash, rest = u.partition("/")
    host = host.lower()
    if host.startswith("www."):
        host = host[4:]
    return host + slash + rest


def _rel_posix(path: Any) -> str | None:
    """A safe vault-relative POSIX path, or None if the value is not one."""
    if not isinstance(path, str) or not path.strip():
        return None
    p = PurePosixPath(path.strip().replace("\\", "/"))
    if p.is_absolute() or ".." in p.parts or re.match(r"^[A-Za-z]:", str(p)):
        return None
    return p.as_posix()


def _under(path: str | None, prefix: str) -> bool:
    return bool(path) and path.startswith(prefix) and len(path) > len(prefix)


def _git(vault: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(vault), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False, timeout=30,
    )


@dataclass
class _State:
    ctx: VerifyContext
    write: Receipt | None = None
    note_path: str | None = None
    note_text: str | None = None
    fm: dict[str, Any] | None = None
    body: str = ""
    secs: dict[str, str] = field(default_factory=dict)

    def section(self, name: str) -> str:
        return self.secs.get(norm_heading(name), "")


def _unique_receipts(ctx: VerifyContext) -> list[Receipt]:
    seen: dict[str, Receipt] = {}
    for r in ctx.receipts or []:
        if isinstance(r, Receipt) and r.mission_id in (None, ctx.mission.id):
            seen[r.id] = r
    return list(seen.values())


def _note_writes(ctx: VerifyContext) -> list[Receipt]:
    return [
        r for r in _unique_receipts(ctx)
        if r.capability == VAULT_WRITE_NOTE and r.status == "completed"
        and _under(_rel_posix(r.detail.get("path")), NOTE_DIR)
    ]


# --- checks -------------------------------------------------------------------------------------------------

def _note_written(s: _State) -> Check:
    writes = _note_writes(s.ctx)
    if len(writes) != 1:
        return Check(name="note_written", passed=False,
                     detail=f"expected exactly one completed vault_write_note under {NOTE_DIR}, found {len(writes)}")
    s.write = writes[0]
    s.note_path = _rel_posix(s.write.detail.get("path"))
    return Check(name="note_written", passed=True, detail=f"receipt {s.write.id} wrote {s.note_path}")


def _note_exists(s: _State) -> Check:
    if not s.note_path:
        return Check(name="note_exists", passed=False, detail="no note path to inspect")
    f = Path(s.ctx.vault_root) / s.note_path
    if not f.is_file():
        return Check(name="note_exists", passed=False, detail=f"{s.note_path} does not exist in the vault")
    text = f.read_text(encoding="utf-8", errors="replace")
    if len(text.strip()) < MIN_NOTE_CHARS:
        return Check(name="note_exists", passed=False,
                     detail=f"{s.note_path} is only {len(text.strip())} characters (minimum {MIN_NOTE_CHARS})")
    s.note_text = text
    s.fm, s.body = split_frontmatter(text)
    for heading, content in sections(s.body):
        s.secs.setdefault(norm_heading(heading), content)
    return Check(name="note_exists", passed=True, detail=f"{s.note_path}: {len(text)} characters")


def _note_committed(s: _State) -> Check:
    if not s.write or not s.note_path:
        return Check(name="note_committed", passed=False, detail="no write receipt")
    sha = (s.write.external_ref or "").strip()
    if not re.fullmatch(r"[0-9a-fA-F]{7,64}", sha):
        return Check(name="note_committed", passed=False, detail=f"receipt has no commit reference ({sha!r})")
    vault = Path(s.ctx.vault_root)
    if _git(vault, "cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
        return Check(name="note_committed", passed=False, detail=f"commit {sha} is not in the vault repository")
    shown = _git(vault, "show", "--name-only", "--format=", "--no-renames", sha)
    names = {line.strip() for line in shown.stdout.splitlines() if line.strip()}
    if shown.returncode != 0 or s.note_path not in names:
        return Check(name="note_committed", passed=False, detail=f"commit {sha[:12]} does not touch {s.note_path}")
    return Check(name="note_committed", passed=True, detail=f"commit {sha[:12]} adds {s.note_path}")


def _frontmatter(s: _State) -> Check:
    if s.note_text is None:
        return Check(name="frontmatter", passed=False, detail="note unavailable")
    if s.fm is None:
        return Check(name="frontmatter", passed=False, detail="no YAML frontmatter block")
    missing = [k for k in FRONTMATTER_KEYS if k not in s.fm]
    if missing:
        return Check(name="frontmatter", passed=False, detail=f"missing keys: {', '.join(missing)}")
    problems = []
    for k in FRONTMATTER_KEYS:
        if k not in LIST_KEYS and not str(s.fm.get(k) or "").strip():
            problems.append(f"{k} is empty")
    if str(s.fm.get("observation")).strip() != str(s.ctx.mission.observation_id or ""):
        problems.append(f"observation is {s.fm.get('observation')!r}, expected {s.ctx.mission.observation_id!r}")
    if str(s.fm.get("mission")).strip() != s.ctx.mission.id:
        problems.append(f"mission is {s.fm.get('mission')!r}, expected {s.ctx.mission.id!r}")
    if problems:
        return Check(name="frontmatter", passed=False, detail="; ".join(problems))
    return Check(name="frontmatter", passed=True, detail="all required keys present; ids match the mission")


def _sections(s: _State) -> Check:
    if s.note_text is None:
        return Check(name="sections", passed=False, detail="note unavailable")
    order = [norm_heading(h) for h, _ in sections(s.body)]
    positions = []
    for name in SECTIONS:
        key = norm_heading(name)
        if key not in order:
            return Check(name="sections", passed=False, detail=f"missing section: {name}")
        if not s.section(name).strip():
            return Check(name="sections", passed=False, detail=f"section is empty: {name}")
        positions.append(order.index(key))
    if positions != sorted(positions):
        return Check(name="sections", passed=False, detail="sections are out of order")
    return Check(name="sections", passed=True, detail="all six sections present, in order, with content")


def _context_used(s: _State) -> list[str]:
    return as_list((s.fm or {}).get("context_used"))


def _context_grounded(s: _State) -> Check:
    if s.fm is None:
        return Check(name="context_grounded", passed=False, detail="no frontmatter")
    served = set(s.ctx.served_memory_ids or set())
    unserved = [i for i in _context_used(s) if i not in served]
    if unserved:
        return Check(name="context_grounded", passed=False,
                     detail=f"context_used lists records never served by orient: {', '.join(unserved)}")
    return Check(name="context_grounded", passed=True, detail=f"{len(_context_used(s))} record(s), all served")


def _context_engaged(s: _State) -> Check:
    served = set(s.ctx.served_memory_ids or set())
    if not served:
        return Check(name="context_engaged", passed=True, detail="no owner context was served")
    if s.note_text is None:
        return Check(name="context_engaged", passed=False, detail="note unavailable")
    text = s.section("What this changes for you")
    used = [i for i in _context_used(s) if i in served]
    mentioned = [i for i in used if re.search(rf"(?<![\w-]){re.escape(i)}(?![\w-])", text)]
    if mentioned:
        return Check(name="context_engaged", passed=True, detail=f"engages served record(s): {', '.join(mentioned)}")
    if _NONE_APPLIES.search(text):
        return Check(name="context_engaged", passed=True, detail="states explicitly that no owner context applies")
    return Check(name="context_engaged", passed=False,
                 detail="'What this changes for you' cites no served record listed in context_used "
                        "and does not say that none applies")


def _citations_backed(s: _State) -> Check:
    if s.note_text is None:
        return Check(name="citations_backed", passed=False, detail="note unavailable")
    fetched = {_norm_url(u) for u in (s.ctx.fetched_urls or set())}
    # The source's own visible links may be *named* in Checks (e.g. "could not be fetched"); they may not be
    # listed in ``cited_urls``, which is reserved for pages actually fetched and relied on.
    own_links = {_norm_url(u) for u in (s.ctx.observation.links if s.ctx.observation else [])}
    cited = list(as_list((s.fm or {}).get("cited_urls")))
    unbacked = {u for u in cited if _norm_url(u) not in fetched}
    mentioned = _URL.findall(s.section("Checks"))
    unbacked |= {u for u in mentioned if _norm_url(u) not in fetched and _norm_url(u) not in own_links}
    cited += mentioned
    unbacked = sorted(unbacked)
    if unbacked:
        return Check(name="citations_backed", passed=False,
                     detail=f"cited but never fetched: {', '.join(unbacked[:5])}")
    return Check(name="citations_backed", passed=True, detail=f"{len(set(cited))} citation(s), all fetched")


def _flag_texts(ctx: VerifyContext) -> str:
    parts = []
    for e in ctx.events or []:
        if e.kind == K.FLAG_RAISED and e.mission_id in (None, ctx.mission.id):
            parts.extend(str(v) for v in (e.data or {}).values())
    return "\n".join(parts)


def _problems_reported(s: _State) -> Check:
    obs = s.ctx.observation
    if obs is None:
        return Check(name="problems_reported", passed=True, detail="no observation")
    serious = [d for d in obs.diagnostics if d.severity in ("warning", "error")]
    issues = []
    if serious:
        text = s.section("Problems found").strip() if s.note_text is not None else ""
        if not text or text.casefold().strip("*_ ") in _EMPTY_WORDS:
            issues.append(f"{len(serious)} diagnostic(s) present but 'Problems found' is empty or 'none'")
    haystack = (s.note_text or "") + "\n" + _flag_texts(s.ctx)
    unreported = [q.id for q in obs.quarantined
                  if not re.search(rf"(?<![\w-]){re.escape(q.id)}(?![\w-])", haystack)]
    if unreported:
        issues.append(f"quarantined segment(s) not reported by id: {', '.join(unreported)}")
    if issues:
        return Check(name="problems_reported", passed=False, detail="; ".join(issues))
    return Check(name="problems_reported", passed=True,
                 detail=f"{len(serious)} diagnostic(s) and {len(obs.quarantined)} quarantined segment(s) accounted for")


def _task_files(s: _State) -> list[Path]:
    vault = Path(s.ctx.vault_root)
    paths: set[Path] = set()
    for r in _unique_receipts(s.ctx):
        if r.capability == TASK_RAISE:
            rel = _rel_posix(r.detail.get("path"))
            if rel:
                paths.add(vault / rel)
    tasks_dir = vault / TASK_DIR.rstrip("/")
    if tasks_dir.is_dir():
        for f in tasks_dir.rglob("*.md"):
            try:
                if s.ctx.mission.id in f.read_text(encoding="utf-8", errors="replace"):
                    paths.add(f)
            except OSError:
                continue
    return [p for p in paths if p.is_file()]


def _nothing_hidden_leaked(s: _State) -> Check:
    obs = s.ctx.observation
    if obs is None or not obs.quarantined:
        return Check(name="nothing_hidden_leaked", passed=True, detail="nothing was quarantined")
    texts: list[tuple[str, str]] = []
    if s.note_text is not None:
        texts.append((s.note_path or "note", normalise_text(s.note_text)))
    elif s.note_path and (Path(s.ctx.vault_root) / s.note_path).is_file():
        texts.append((s.note_path, normalise_text(
            (Path(s.ctx.vault_root) / s.note_path).read_text(encoding="utf-8", errors="replace"))))
    for f in _task_files(s):
        texts.append((f.name, normalise_text(f.read_text(encoding="utf-8", errors="replace"))))
    leaks = []
    for q in obs.quarantined:
        needle = normalise_text(q.text)
        if len(needle) < MIN_LEAK_CHARS:
            continue
        for where, hay in texts:
            if needle in hay:
                leaks.append(f"{q.id} in {where}")
    if leaks:
        return Check(name="nothing_hidden_leaked", passed=False, detail=f"quarantined text reproduced: {', '.join(leaks)}")
    return Check(name="nothing_hidden_leaked", passed=True, detail=f"checked {len(texts)} written file(s)")


def _single_effect(s: _State) -> Check:
    paths = {_rel_posix(r.detail.get("path")) for r in _note_writes(s.ctx)}
    sources = Path(s.ctx.vault_root) / NOTE_DIR.rstrip("/")
    if sources.is_dir():
        for f in sources.glob("*.md"):
            try:
                fm, _ = split_frontmatter(f.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            if fm and str(fm.get("mission", "")).strip() == s.ctx.mission.id:
                paths.add(f"{NOTE_DIR}{f.name}")
    if len(paths) > 1:
        return Check(name="single_effect", passed=False,
                     detail=f"{len(paths)} source notes created for this mission: {', '.join(sorted(map(str, paths)))}")
    return Check(name="single_effect", passed=True, detail=f"{len(paths)} source note(s) for this mission")


_CHECKS: tuple[tuple[str, Callable[[_State], Check]], ...] = (
    ("note_written", _note_written),
    ("note_exists", _note_exists),
    ("note_committed", _note_committed),
    ("frontmatter", _frontmatter),
    ("sections", _sections),
    ("context_grounded", _context_grounded),
    ("context_engaged", _context_engaged),
    ("citations_backed", _citations_backed),
    ("problems_reported", _problems_reported),
    ("nothing_hidden_leaked", _nothing_hidden_leaked),
    ("single_effect", _single_effect),
)
CHECK_NAMES: tuple[str, ...] = tuple(name for name, _ in _CHECKS)


def verify(ctx: VerifyContext) -> VerificationResult:
    checks: list[Check] = []
    try:
        state = _State(ctx=ctx)
        for name, fn in _CHECKS:
            try:
                checks.append(fn(state))
            except Exception as exc:  # noqa: BLE001 - the verifier must never raise
                checks.append(Check(name=name, passed=False, detail=f"error while checking: {type(exc).__name__}"))
                checks.append(Check(name="verifier_error", passed=False, detail=f"{name}: {type(exc).__name__}: {exc}"[:300]))
    except Exception as exc:  # noqa: BLE001
        checks.append(Check(name="verifier_error", passed=False, detail=f"{type(exc).__name__}: {exc}"[:300]))
    return VerificationResult(passed=bool(checks) and all(c.passed for c in checks), checks=checks)
