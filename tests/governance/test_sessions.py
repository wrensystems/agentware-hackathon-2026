from __future__ import annotations

import hashlib

import pytest

from habitat.contracts.common import KillEngaged, LeaseConflict, NotFound, PolicyDenied, Unauthorized
from habitat.contracts.events import K
from habitat.contracts.governance import SessionRegistry
from habitat.governance import create_governance

from .conftest import FakeLedger, FakeMissions


def test_issue_returns_token_and_stores_only_its_hash(hab):
    session, token = hab.gov.sessions.issue(mission_id="mis_a", runtime="scripted", model="m1")
    assert isinstance(hab.gov.sessions, SessionRegistry)
    assert token.startswith("hab_") and len(token) > 40
    rows = hab.db.query("SELECT * FROM gov_sessions")
    assert len(rows) == 1
    assert token not in [str(v) for v in tuple(rows[0])]
    assert rows[0]["token_hash"] == hashlib.sha256(token.encode()).hexdigest()
    assert hab.ledger.of(K.SESSION_ISSUED)[0].data == {"runtime": "scripted", "model": "m1"}
    assert hab.ledger.of(K.SESSION_ISSUED)[0].session_id == session.id


def test_authenticate_resolves_active_session(hab):
    session, token = hab.gov.sessions.issue(mission_id="mis_a", runtime="r", model="m")
    assert hab.gov.sessions.authenticate(token).id == session.id


@pytest.mark.parametrize("bad", ["", "hab_", "hab_nope", "nothab_x", None, 123, "hab_" + "x" * 1000])
def test_unknown_tokens_are_unauthorized(hab, bad):
    hab.gov.sessions.issue(mission_id="mis_a", runtime="r", model="m")
    with pytest.raises(Unauthorized):
        hab.gov.sessions.authenticate(bad)


def test_revoked_token_cannot_authenticate(hab):
    session, token = hab.gov.sessions.issue(mission_id="mis_a", runtime="r", model="m")
    hab.gov.sessions.revoke(session.id, reason="test")
    with pytest.raises(Unauthorized):
        hab.gov.sessions.authenticate(token)
    assert hab.gov.sessions.get(session.id).state == "revoked"
    assert hab.ledger.of(K.SESSION_REVOKED)[0].data == {"reason": "test"}
    hab.gov.sessions.revoke(session.id, reason="again")  # idempotent, no second event
    assert len(hab.ledger.of(K.SESSION_REVOKED)) == 1


def test_exited_token_cannot_authenticate(hab):
    session, token = hab.gov.sessions.issue(mission_id="mis_a", runtime="r", model="m")
    hab.gov.sessions.mark_exited(session.id, exit_code=0)
    with pytest.raises(Unauthorized):
        hab.gov.sessions.authenticate(token)
    s = hab.gov.sessions.get(session.id)
    assert s.state == "exited" and s.ended_at is not None
    assert hab.ledger.of(K.SESSION_EXITED)[0].data == {"exit_code": 0}


def test_issue_refuses_while_engaged(hab):
    hab.gov.kill.reset()
    import asyncio
    asyncio.run(hab.gov.kill.trigger(reason="t"))
    with pytest.raises(KillEngaged):
        hab.gov.sessions.issue(mission_id="mis_a", runtime="r", model="m")


def test_one_active_session_per_mission(hab):
    s1, _ = hab.gov.sessions.issue(mission_id="mis_a", runtime="r", model="m")
    with pytest.raises(LeaseConflict):
        hab.gov.sessions.issue(mission_id="mis_a", runtime="r", model="m")
    hab.gov.sessions.mark_exited(s1.id, exit_code=1)
    s2, _ = hab.gov.sessions.issue(mission_id="mis_a", runtime="r", model="m")
    assert s2.id != s1.id
    hab.gov.sessions.issue(mission_id="mis_b", runtime="r", model="m")
    assert {s.mission_id for s in hab.gov.sessions.active()} == {"mis_a", "mis_b"}


def test_attest_accepts_permitted_tools(hab):
    session, token = hab.gov.sessions.issue(mission_id="mis_a", runtime="r", model="m")
    hab.gov.sessions.attest(session.id, ["orient", "report"], permitted=["orient", "report", "flag"])
    assert hab.gov.sessions.get(session.id).attested_tools == ["orient", "report"]
    assert hab.ledger.of(K.SESSION_ATTESTED)[0].data == {"tool_names": ["orient", "report"]}
    hab.gov.sessions.authenticate(token)


def test_attest_rejects_foreign_tools_and_revokes(hab):
    session, token = hab.gov.sessions.issue(mission_id="mis_a", runtime="r", model="m")
    with pytest.raises(PolicyDenied):
        hab.gov.sessions.attest(session.id, ["orient", "shell_exec"], permitted=["orient"])
    assert hab.gov.sessions.get(session.id).state == "revoked"
    rej = hab.ledger.of(K.SESSION_REJECTED)[0]
    assert rej.data["foreign_tools"] == ["shell_exec"] and rej.data["reason"]
    with pytest.raises(Unauthorized):
        hab.gov.sessions.authenticate(token)


def test_attest_on_revoked_session_is_denied(hab):
    session, _ = hab.gov.sessions.issue(mission_id="mis_a", runtime="r", model="m")
    hab.gov.sessions.revoke(session.id, reason="x")
    with pytest.raises(PolicyDenied):
        hab.gov.sessions.attest(session.id, ["orient"], permitted=["orient"])


def test_revoke_all_and_get_unknown(hab):
    a, _ = hab.gov.sessions.issue(mission_id="mis_a", runtime="r", model="m")
    b, _ = hab.gov.sessions.issue(mission_id="mis_b", runtime="r", model="m")
    assert sorted(hab.gov.sessions.revoke_all(reason="all")) == sorted([a.id, b.id])
    assert hab.gov.sessions.active() == []
    with pytest.raises(NotFound):
        hab.gov.sessions.get("ses_nope")


def test_sessions_survive_restart(tmp_path):
    from habitat.store import Database

    db = Database(tmp_path / "h.sqlite")
    gov = create_governance(db, FakeLedger(), FakeMissions(), vault_root=tmp_path)
    s, token = gov.sessions.issue(mission_id="mis_a", runtime="r", model="m")
    db.close()
    db2 = Database(tmp_path / "h.sqlite")
    gov2 = create_governance(db2, FakeLedger(), FakeMissions(), vault_root=tmp_path)
    assert gov2.sessions.authenticate(token).id == s.id
    db2.close()
