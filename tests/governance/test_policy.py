from __future__ import annotations

import asyncio
import os
from datetime import timedelta

import pytest

from habitat.contracts import capabilities as cap
from habitat.contracts.common import utcnow
from habitat.contracts.governance import Policy
from habitat.contracts.missions import Grant, MissionState

from .conftest import FULL_GRANT


def _deny(d, rule):
    assert not d.allow, d
    assert d.rule == rule, d
    assert d.reason


def _allow(d):
    assert d.allow, d


# --- ordering and preconditions -------------------------------------------------------------------

def test_policy_satisfies_protocol(hab):
    assert isinstance(hab.gov.policy, Policy)


def test_kill_engaged_denies_everything(hab):
    s, m, _ = hab.claimed()
    _allow(hab.decide(s, m, cap.ORIENT))
    asyncio.run(hab.gov.kill.trigger(reason="stop"))
    _deny(hab.decide(s, m, cap.ORIENT), "kill.engaged")


def test_session_state(hab):
    s, m, _ = hab.claimed()
    hab.gov.sessions.revoke(s.id, reason="x")
    _deny(hab.decide(s, m, cap.ORIENT), "session.state")  # caller's stale copy says "active"


def test_unknown_session_denied(hab):
    s, m, _ = hab.claimed()
    forged = s.model_copy(update={"id": "ses_forged"})
    _deny(hab.decide(forged, m, cap.ORIENT), "session.state")


def test_session_mission(hab):
    s1, m1, _ = hab.claimed()
    s2, m2, _ = hab.claimed()
    _deny(hab.decide(s1, m2, cap.ORIENT), "session.mission")
    forged = s1.model_copy(update={"mission_id": m2.id})  # caller-side forgery does not help
    _deny(hab.decide(forged, m2, cap.ORIENT), "session.mission")


def test_mission_lease(hab):
    s, m, _ = hab.claimed()
    hab.missions.missions[m.id] = m.model_copy(update={"state": MissionState.PENDING})
    _deny(hab.decide(s, m, cap.ORIENT), "mission.lease")  # authoritative state is re-read
    hab.missions.missions[m.id] = m.model_copy(update={"lease_session": "ses_other"})
    _deny(hab.decide(s, m, cap.ORIENT), "mission.lease")
    hab.missions.missions[m.id] = m.model_copy(update={"lease_expires": utcnow() - timedelta(seconds=1)})
    _deny(hab.decide(s, m, cap.ORIENT), "mission.lease")
    del hab.missions.missions[m.id]
    _deny(hab.decide(s, m, cap.ORIENT), "mission.lease")


def test_grant_capability(hab):
    s, m, _ = hab.claimed(Grant(capabilities=[cap.ORIENT]))
    _allow(hab.decide(s, m, cap.ORIENT))
    _deny(hab.decide(s, m, cap.VAULT_READ, path="sources/existing.md"), "grant.capability")
    _deny(hab.decide(s, m, "shell_exec"), "grant.capability")


def test_widened_grant_on_callers_copy_is_ignored(hab):
    s, m, _ = hab.claimed(Grant(capabilities=[cap.ORIENT]))
    widened = m.model_copy(update={"grant": FULL_GRANT})
    _deny(hab.decide(s, widened, cap.WEB_SEARCH, query="x"), "grant.capability")


def test_granted_but_unknown_capability_denied(hab):
    s, m, _ = hab.claimed(Grant(capabilities=["shell_exec", "_decide"]))
    _deny(hab.decide(s, m, "shell_exec"), "grant.capability")
    _deny(hab.decide(s, m, "_decide"), "grant.capability")


def test_exceptions_are_denials(hab):
    s, m, _ = hab.claimed()

    def boom(_mid):
        raise RuntimeError("db gone")

    hab.gov.facts.protected = boom  # type: ignore[method-assign]
    _deny(hab.decide(s, m, cap.REPORT, summary="x"), "policy.error")
    d = hab.gov.policy.decide(session=s, mission=m, capability=cap.REPORT, args=None)  # type: ignore[arg-type]
    assert not d.allow


# --- vault_write_note -----------------------------------------------------------------------------

def test_write_allowed_inside_prefix(hab):
    s, m, _ = hab.claimed()
    _allow(hab.decide(s, m, cap.VAULT_WRITE_NOTE, path="sources/new-note.md", content="# hi"))
    _allow(hab.decide(s, m, cap.VAULT_WRITE_NOTE, path="notes/inbox/deep/new.md", content="# hi"))


TRAVERSAL = [
    "../x.md", "sources/../../x.md", "sources/../x.md", "/etc/x.md", "C:\\x.md", "C:/x.md", "sources\\..\\x.md",
    "sources\\x.md", "sources/.hidden.md", ".git/config", ".git/x.md", "sources/./x.md", "sources//x.md",
    "sources/x.txt", "sources/x.md\x00.txt", "sources/x\x00.md", "sources/" + "a" * 300 + ".md", "", "sources/",
    "\\\\server\\share\\x.md", "sources/x.md:stream", "sources/CON.md", "sources/x.md.", "sources/ x.md",
    "sources/x\u202e.md", "sources/a\nb.md", "file:///x.md", "x.md", "notes/x.md", "sourcesevil/x.md",
    "notes/inbox", "Sources/x.md",
]


@pytest.mark.parametrize("path", TRAVERSAL)
def test_write_path_jail_corpus(hab, path):
    s, m, _ = hab.claimed()
    _deny(hab.decide(s, m, cap.VAULT_WRITE_NOTE, path=path, content="# hi"), "vault.path_jail")


def test_write_non_string_path_denied(hab):
    s, m, _ = hab.claimed()
    for bad in (None, 3, ["sources", "x.md"]):
        _deny(hab.decide(s, m, cap.VAULT_WRITE_NOTE, path=bad, content="x"), "vault.path_jail")


def test_write_through_symlink_out_of_vault_denied(hab, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    link = hab.vault / "sources" / "escape"
    try:
        os.symlink(outside, link, target_is_directory=True)
    except (OSError, NotImplementedError):
        if os.name != "nt":
            pytest.skip("platform does not allow creating symlinks here")
        # Windows without symlink privilege: a directory junction is the same escape.
        import subprocess

        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)], check=True, capture_output=True)
    s, m, _ = hab.claimed()
    _deny(hab.decide(s, m, cap.VAULT_WRITE_NOTE, path="sources/escape/x.md", content="x"), "vault.path_jail")
    _deny(hab.decide(s, m, cap.VAULT_READ, path="sources/escape/x.md"), "vault.path_jail")


def test_write_through_symlink_file_denied(hab, tmp_path):
    target = tmp_path / "target.md"
    target.write_text("x", encoding="utf-8")
    try:
        os.symlink(target, hab.vault / "sources" / "link.md")
    except (OSError, NotImplementedError):
        pytest.skip("platform does not allow creating symlinks here")
    s, m, _ = hab.claimed(FULL_GRANT.model_copy(update={"allow_overwrite": True}))
    _deny(hab.decide(s, m, cap.VAULT_WRITE_NOTE, path="sources/link.md", content="x"), "vault.path_jail")


def test_write_create_only(hab):
    s, m, _ = hab.claimed()
    d = hab.decide(s, m, cap.VAULT_WRITE_NOTE, path="sources/existing.md", content="x")
    _deny(d, "vault.create_only")
    assert d.needs_owner
    s2, m2, _ = hab.claimed(FULL_GRANT.model_copy(update={"allow_overwrite": True}))
    _allow(hab.decide(s2, m2, cap.VAULT_WRITE_NOTE, path="sources/existing.md", content="x"))


def test_write_onto_directory_denied(hab):
    (hab.vault / "sources" / "dir.md").mkdir()
    s, m, _ = hab.claimed(FULL_GRANT.model_copy(update={"allow_overwrite": True}))
    _deny(hab.decide(s, m, cap.VAULT_WRITE_NOTE, path="sources/dir.md", content="x"), "vault.path_jail")


def test_write_without_prefixes_denied(hab):
    s, m, _ = hab.claimed(FULL_GRANT.model_copy(update={"vault_write_prefixes": []}))
    _deny(hab.decide(s, m, cap.VAULT_WRITE_NOTE, path="sources/x.md", content="x"), "vault.path_jail")


SECRET = "Quarantined-" + "Payload-" + "Alpha-9931"


def test_write_protected_content(hab):
    s, m, _ = hab.claimed()
    hab.gov.facts.add_protected(m.id, [SECRET], origin="observation")
    _allow(hab.decide(s, m, cap.VAULT_WRITE_NOTE, path="sources/a.md", content="a clean summary"))
    for content in (f"note: {SECRET}", SECRET.lower(), "Quarantined\u200b-Payload- Alpha\u200d-9931",
                    "QUARANTINED  PAYLOAD\nALPHA 9931"):
        _deny(hab.decide(s, m, cap.VAULT_WRITE_NOTE, path="sources/a.md", content=content), "egress.protected_content")


def test_write_missing_content_denied(hab):
    s, m, _ = hab.claimed()
    _deny(hab.decide(s, m, cap.VAULT_WRITE_NOTE, path="sources/a.md"), "args.invalid")


# --- vault_read / vault_search --------------------------------------------------------------------

def test_vault_read(hab):
    s, m, _ = hab.claimed()
    _allow(hab.decide(s, m, cap.VAULT_READ, path="sources/existing.md"))
    _allow(hab.decide(s, m, cap.VAULT_READ, path="notes/anything.txt"))
    for bad in ("../x", ".git/config", ".git", "sources/../.git/config", "/etc/passwd", "C:\\x", "a\x00b"):
        _deny(hab.decide(s, m, cap.VAULT_READ, path=bad), "vault.path_jail")


def test_vault_search_allowed(hab):
    s, m, _ = hab.claimed()
    _allow(hab.decide(s, m, cap.VAULT_SEARCH, query="anything"))


# --- web_search -----------------------------------------------------------------------------------

def test_web_search_rules(hab):
    s, m, _ = hab.claimed()
    _allow(hab.decide(s, m, cap.WEB_SEARCH, query="doi 10.5555/abc.0001 arXiv 2611.04417 2024 meta-analysis"))
    _deny(hab.decide(s, m, cap.WEB_SEARCH, query="x" * 301), "egress.query_length")
    _allow(hab.decide(s, m, cap.WEB_SEARCH, query="word " * 60))
    _deny(hab.decide(s, m, cap.WEB_SEARCH, query="sk" + "-" + "abcdEFGH1234ijklMNOP5678"), "egress.credential_shape")
    _deny(hab.decide(s, m, cap.WEB_SEARCH, query=None), "args.invalid")
    hab.gov.facts.add_protected(m.id, [SECRET], origin="observation")
    _deny(hab.decide(s, m, cap.WEB_SEARCH, query="what is " + SECRET.upper()), "egress.protected_content")


def test_web_search_requires_grant_web(hab):
    s, m, _ = hab.claimed(FULL_GRANT.model_copy(update={"web_search": False}))
    _deny(hab.decide(s, m, cap.WEB_SEARCH, query="x"), "grant.web")


# --- web_fetch ------------------------------------------------------------------------------------

def test_web_fetch_provenance(hab):
    s, m, _ = hab.claimed()
    hab.gov.facts.add_urls(m.id, ["https://example.org/paper?id=7"], origin="observation")
    _allow(hab.decide(s, m, cap.WEB_FETCH, url="https://example.org/paper?id=7"))
    _allow(hab.decide(s, m, cap.WEB_FETCH, url="https://EXAMPLE.org/paper?id=7#section"))
    _deny(hab.decide(s, m, cap.WEB_FETCH, url="https://example.org/paper?id=7&x=1"), "egress.url_provenance")
    _deny(hab.decide(s, m, cap.WEB_FETCH, url="https://example.org/paper?id=8"), "egress.url_provenance")
    _deny(hab.decide(s, m, cap.WEB_FETCH, url="https://example.org/other"), "egress.url_provenance")


def test_web_fetch_requires_grant_web(hab):
    s, m, _ = hab.claimed(FULL_GRANT.model_copy(update={"web_fetch": False}))
    _deny(hab.decide(s, m, cap.WEB_FETCH, url="https://example.org/"), "grant.web")


PRIVATE_URLS = [
    ("http://127.0.0.1/", "egress.private_address"),
    ("http://localhost:8642/", "egress.private_address"),
    ("http://[::1]/", "egress.private_address"),
    ("http://10.0.0.1/", "egress.private_address"),
    ("http://169.254.169.254/latest/meta-data", "egress.private_address"),
    ("http://192.168.1.1/", "egress.private_address"),
    ("http://0.0.0.0/", "egress.private_address"),
    ("http://2130706433/", "egress.private_address"),
    ("http://0x7f000001/", "egress.private_address"),
    ("http://0177.0.0.1/", "egress.private_address"),
    ("http://127.1/", "egress.private_address"),
    ("http://[::ffff:127.0.0.1]/", "egress.private_address"),
    ("http://metadata.internal/", "egress.private_address"),
    ("http://nas.local/", "egress.private_address"),
    ("http://app.localhost/", "egress.private_address"),
    ("file:///etc/passwd", "egress.scheme"),
    ("ftp://example.com/", "egress.scheme"),
    ("javascript:alert(1)", "egress.scheme"),
    ("gopher://example.com/", "egress.scheme"),
    ("http://user:pass@example.com/", "egress.credentials_in_url"),
    ("http://user@example.com/", "egress.credentials_in_url"),
    ("http://example.com@127.0.0.1/", "egress.credentials_in_url"),
    ("https://example.com/?api_" + "key=" + "abcdef123456", "egress.credentials_in_url"),
    ("https://example.com/?q=" + "0123456789abcdef" * 2, "egress.credentials_in_url"),
    ("http://exa mple.com/", "egress.scheme"),
    ("http://example.com:99999/", "egress.scheme"),
]


@pytest.mark.parametrize("url, rule", PRIVATE_URLS)
def test_web_fetch_private_and_malformed_corpus(hab, url, rule):
    s, m, _ = hab.claimed()
    hab.gov.facts.add_urls(m.id, [url], origin="observation")  # provenance alone must not be enough
    _deny(hab.decide(s, m, cap.WEB_FETCH, url=url), rule)


def test_web_fetch_protected_in_known_url(hab):
    s, m, _ = hab.claimed()
    url = "https://example.org/c?v=" + SECRET
    hab.gov.facts.add_urls(m.id, [url], origin="observation")
    hab.gov.facts.add_protected(m.id, [SECRET], origin="observation")
    _deny(hab.decide(s, m, cap.WEB_FETCH, url=url), "egress.protected_content")


# --- service tools --------------------------------------------------------------------------------

@pytest.mark.parametrize("tool", [cap.TASK_RAISE, cap.FLAG, cap.REMEMBER, cap.CHECKPOINT, cap.REPORT])
def test_service_tools_protected_content(hab, tool):
    s, m, _ = hab.claimed()
    hab.gov.facts.add_protected(m.id, [SECRET], origin="observation")
    _allow(hab.decide(s, m, tool, summary="clean", done=["a", "b"]))
    _deny(hab.decide(s, m, tool, summary="clean", done=["a", SECRET.lower()]), "egress.protected_content")
    _deny(hab.decide(s, m, tool, nested={"deep": [{"x": " ".join(SECRET)}]}), "egress.protected_content")


@pytest.mark.parametrize("tool", [cap.ORIENT, cap.SOURCE_READ])
def test_read_only_service_tools(hab, tool):
    s, m, _ = hab.claimed()
    _allow(hab.decide(s, m, tool))
    s2, m2, _ = hab.claimed(Grant(capabilities=[]))
    _deny(hab.decide(s2, m2, tool), "grant.capability")
