"""Policy: a pure, total, model-free decision on every capability request.

Pure means no side effects (it reads authoritative session and mission state, it never writes). Total means
any exception is a denial with rule ``policy.error``. The caller's ``Session`` and ``Mission`` objects are not
trusted on their own: state, ownership, lease and grant are re-read from the registries when available.
"""
from __future__ import annotations

import os
import stat
import unicodedata
from pathlib import Path
from typing import Any, Callable
from urllib.parse import unquote, urlsplit

from habitat.contracts import capabilities as cap
from habitat.contracts.common import utcnow
from habitat.contracts.governance import MissionFacts, PolicyDecision, Session, SessionRegistry
from habitat.contracts.missions import Mission, MissionService, MissionState

from .egress import credential_shaped, leaks_protected, private_host, carries_identifier

MAX_PATH = 240
MAX_COMPONENT = 120
MAX_QUERY = 300
_WINDOWS_RESERVED = {"con", "prn", "aux", "nul", "conin$", "conout$"} | {f"com{i}" for i in range(10)} | {
    f"lpt{i}" for i in range(10)
}


class _Deny(Exception):
    def __init__(self, rule: str, reason: str, needs_owner: bool = False):
        super().__init__(rule)
        self.decision = PolicyDecision(allow=False, rule=rule, reason=reason, needs_owner=needs_owner)


def _deny(rule: str, reason: str, needs_owner: bool = False) -> None:
    raise _Deny(rule, reason, needs_owner)


def _is_link(p: Path) -> bool:
    """Symlink, Windows junction or any other reparse point."""
    try:
        st = os.lstat(p)
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def jail_parts(path: Any) -> list[str]:
    """Syntactic jail. Returns the path's components or raises ``_Deny('vault.path_jail', ...)``."""
    rule = "vault.path_jail"
    if not isinstance(path, str) or not path:
        _deny(rule, "The path must be a non-empty vault-relative string.")
    if len(path) > MAX_PATH:
        _deny(rule, f"The path is longer than {MAX_PATH} characters.")
    if any(unicodedata.category(ch) in ("Cc", "Cf", "Zl", "Zp") for ch in path):
        _deny(rule, "The path contains control or invisible characters.")
    if "\\" in path:
        _deny(rule, "Use forward slashes; backslashes are not allowed in vault paths.")
    if ":" in path:
        _deny(rule, "Drive letters, schemes and ':' are not allowed in vault paths.")
    if path.startswith("/"):
        _deny(rule, "The path must be relative to the vault, not absolute.")
    parts = path.split("/")
    for part in parts:
        if part == "":
            _deny(rule, "The path contains an empty component (a doubled or trailing '/').")
        if part.startswith("."):
            _deny(rule, "Hidden components, '.' and '..' are not allowed in vault paths.")
        if part != part.strip() or part.endswith("."):
            _deny(rule, "Path components may not start or end with spaces or end with '.'.")
        if len(part) > MAX_COMPONENT:
            _deny(rule, "A path component is too long.")
        if part.split(".", 1)[0].lower() in _WINDOWS_RESERVED:
            _deny(rule, "The path uses a reserved device name.")
        if any(c in part for c in '<>"|?*'):
            _deny(rule, "The path contains characters that are not portable.")
    return parts


def jail_resolve(vault_root: Path, parts: list[str]) -> Path:
    """Filesystem jail: no component may be a symlink/junction, and the result must stay inside the vault."""
    rule = "vault.path_jail"
    root = Path(vault_root).resolve()
    p = root
    for part in parts:
        p = p / part
        if _is_link(p):
            _deny(rule, "The path passes through a link; links are not followed.")
    resolved = p.resolve(strict=False)
    try:
        resolved.relative_to(root)
    except ValueError:
        _deny(rule, "The path resolves outside the vault.")
    if resolved == root:
        _deny(rule, "The path must name a file inside the vault.")
    return p


class HabitatPolicy:
    def __init__(
        self,
        *,
        facts: MissionFacts,
        vault_root: Path,
        kill_engaged: Callable[[], bool],
        sessions: SessionRegistry | None = None,
        missions: MissionService | None = None,
    ):
        self._facts = facts
        self._vault_root = Path(vault_root)
        self._kill_engaged = kill_engaged
        self._sessions = sessions
        self._missions = missions
        self._rules: dict[str, Any] = {}

    def register(self, capability: str, rule: Any = None) -> None:
        """Make a capability known to policy. ``rule`` is its own pure rule (``RuleFn``) or None. The common
        checks — kill switch, session, lease, grant, protected content in every string argument — always
        apply first; a registered capability can add restrictions, never remove these."""
        if not isinstance(capability, str) or not capability or capability in cap.ALL_TOOLS:
            raise ValueError(f"cannot register {capability!r}")
        self._rules[capability] = rule

    def decide(self, *, session: Session, mission: Mission, capability: str, args: dict[str, Any]) -> PolicyDecision:
        try:
            self._decide(session, mission, capability, args)
        except _Deny as d:
            return d.decision
        except Exception:  # total: anything unexpected is a denial
            return PolicyDecision(allow=False, rule="policy.error", reason="The request could not be evaluated safely.")
        return PolicyDecision(allow=True, rule="allow", reason="Permitted by the mission's grant.")

    # ------------------------------------------------------------------------------------------------
    def _decide(self, session: Session, mission: Mission, capability: str, args: dict[str, Any]) -> None:
        if self._kill_engaged():
            _deny("kill.engaged", "The kill switch is engaged; nothing may run until the owner resets it.")

        # 2. session: authoritative state from the registry, not the caller's copy
        if self._sessions is not None:
            try:
                session = self._sessions.get(session.id)
            except Exception:
                _deny("session.state", "This session is not known to the habitat.")
        if session.state != "active":
            _deny("session.state", f"This session is {session.state}; it may not act.")
        if session.mission_id != mission.id:
            _deny("session.mission", "This session does not belong to this mission.")

        # 3. lease: authoritative mission (and therefore grant) from the mission service
        if self._missions is not None:
            try:
                fresh = self._missions.get(mission.id)
            except Exception:
                _deny("mission.lease", "The mission is not known to the habitat.")
            if fresh.id != mission.id:
                _deny("mission.lease", "The mission is not known to the habitat.")
            mission = fresh
        if mission.state != MissionState.CLAIMED or mission.lease_session != session.id:
            _deny("mission.lease", "The mission is not currently leased to this session.")
        if mission.lease_expires is not None and mission.lease_expires < utcnow():
            _deny("mission.lease", "This session's lease on the mission has expired.")

        # 4. grant
        grant = mission.grant
        if not isinstance(capability, str) or capability not in grant.capabilities:
            _deny("grant.capability", f"The mission's grant does not include '{capability}'.")
        if not isinstance(args, dict):
            _deny("args.invalid", "Arguments must be an object.")

        # 5. per capability
        if capability in cap.ALL_TOOLS:
            handler = getattr(self, f"_cap_{capability}", None)
            if handler is None:
                _deny("grant.capability", f"'{capability}' is not a habitat capability.")
            handler(session, mission, args)
            return
        if capability not in self._rules:
            _deny("grant.capability", f"'{capability}' is not a habitat capability.")
        # A registered capability (an organ's, or a kernel service tool): nothing protected may ride in any
        # argument, then its own rule decides.
        self._no_protected_in_args(mission, args)
        rule = self._rules[capability]
        if rule is not None:
            decision = rule(mission, args)
            if decision is not None and not decision.allow:
                raise _Deny(str(decision.rule), str(decision.reason), bool(decision.needs_owner))

    # --- helpers ----------------------------------------------------------------------------------
    @staticmethod
    def _str_arg(args: dict[str, Any], name: str) -> str:
        value = args.get(name)
        if not isinstance(value, str):
            _deny("args.invalid", f"'{name}' must be a string.")
        return value

    def _no_protected(self, mission: Mission, *texts: str) -> None:
        protected = self._facts.protected(mission.id)
        if protected and any(leaks_protected(t, protected) for t in texts):
            _deny(
                "egress.protected_content",
                "This would carry protected content (quarantined or credential-like text from a source) out of "
                "its context. Paraphrase without reproducing it.",
            )

    def _no_protected_in_args(self, mission: Mission, args: Any) -> None:
        texts: list[str] = []

        def walk(v: Any, depth: int = 0) -> None:
            if depth > 20:
                _deny("args.invalid", "Arguments are nested too deeply.")
            if isinstance(v, str):
                texts.append(v)
            elif isinstance(v, dict):
                for k, x in v.items():
                    walk(k, depth + 1)
                    walk(x, depth + 1)
            elif isinstance(v, (list, tuple)):
                for x in v:
                    walk(x, depth + 1)

        walk(args)
        self._no_protected(mission, *texts)

    # --- capabilities -----------------------------------------------------------------------------
    def _cap_vault_write_note(self, session: Session, mission: Mission, args: dict[str, Any]) -> None:
        path = args.get("path")
        parts = jail_parts(path)
        if not parts[-1].endswith(".md"):
            _deny("vault.path_jail", "Notes must be Markdown files ending in '.md'.")
        prefixes = []
        for prefix in mission.grant.vault_write_prefixes:
            try:
                prefixes.append(jail_parts(prefix.strip("/")))
            except _Deny:
                continue
        if not any(len(parts) > len(pp) and parts[: len(pp)] == pp for pp in prefixes):
            allowed = ", ".join(mission.grant.vault_write_prefixes) or "(none)"
            _deny("vault.path_jail", f"Writes are confined to these vault folders: {allowed}.")
        target = jail_resolve(self._vault_root, parts)
        if os.path.lexists(target):
            if target.is_dir():
                _deny("vault.path_jail", "The path names a folder, not a note.")
            if not mission.grant.allow_overwrite:
                _deny(
                    "vault.create_only",
                    "A note already exists at this path and this mission may only create new notes. The owner can "
                    "approve an overwrite.",
                    needs_owner=True,
                )
        content = args.get("content")
        if not isinstance(content, str):
            _deny("args.invalid", "'content' must be a string.")
        self._no_protected(mission, content, path)

    def _cap_vault_read(self, session: Session, mission: Mission, args: dict[str, Any]) -> None:
        parts = jail_parts(args.get("path"))
        if any(p.lower() == ".git" or p.lower().startswith(".git") for p in parts):
            _deny("vault.path_jail", "The vault's version-control data is not readable.")
        jail_resolve(self._vault_root, parts)

    def _cap_vault_search(self, session: Session, mission: Mission, args: dict[str, Any]) -> None:
        return None

    def _cap_web_search(self, session: Session, mission: Mission, args: dict[str, Any]) -> None:
        if not mission.grant.web_search:
            _deny("grant.web", "This mission is not granted web search.")
        query = self._str_arg(args, "query")
        if len(query) > MAX_QUERY:
            _deny("egress.query_length", f"Search queries are limited to {MAX_QUERY} characters.")
        self._no_protected(mission, query)
        if credential_shaped(query):
            _deny("egress.credential_shape", "The query contains credential-shaped text; it will not be sent out.")
        if carries_identifier(query, self._facts.identifiers(mission.id)):
            _deny(
                "egress.source_identifier",
                "The query contains a reference code or number copied from the source. Identifiers from a source "
                "are not sent to outside search. Search by topic instead.",
            )

    def _cap_web_fetch(self, session: Session, mission: Mission, args: dict[str, Any]) -> None:
        if not mission.grant.web_fetch:
            _deny("grant.web", "This mission is not granted web fetch.")
        url = self._str_arg(args, "url")
        if len(url) > 4096 or any(ord(c) <= 0x20 or ord(c) == 0x7F for c in url):
            _deny("egress.scheme", "The URL is malformed.")
        try:
            parts = urlsplit(url)
            host = parts.hostname
            _ = parts.port
        except ValueError:
            _deny("egress.scheme", "The URL is malformed.")
        if parts.scheme.lower() not in ("http", "https"):
            _deny("egress.scheme", "Only http and https URLs may be fetched.")
        if "@" in parts.netloc or parts.username is not None or parts.password is not None:
            _deny("egress.credentials_in_url", "URLs carrying credentials (user:password@) are refused.")
        if parts.query and (credential_shaped(parts.query) or credential_shaped(unquote(parts.query))):
            _deny("egress.credentials_in_url", "The URL's query string contains credential-shaped text.")
        reason = private_host(host or "")
        if reason:
            _deny("egress.private_address", reason[:1].upper() + reason[1:] + ".")
        if not self._facts.knows_url(mission.id, url):
            _deny(
                "egress.url_provenance",
                "Only URLs that reached this mission through a trusted channel (the source's visible links, a "
                "search result, or a link on a fetched page) may be fetched, exactly as given.",
            )
        self._no_protected(mission, url, unquote(url))

    def _cap_service(self, session: Session, mission: Mission, args: dict[str, Any]) -> None:
        self._no_protected_in_args(mission, args)

    _cap_task_raise = _cap_service
    _cap_flag = _cap_service
    _cap_remember = _cap_service
    _cap_checkpoint = _cap_service
    _cap_report = _cap_service

    def _cap_orient(self, session: Session, mission: Mission, args: dict[str, Any]) -> None:
        return None

    _cap_source_read = _cap_orient
