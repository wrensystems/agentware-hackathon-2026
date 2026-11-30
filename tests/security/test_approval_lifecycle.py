"""The approval lifecycle: an owner's approval authorises exactly one rule's objection to exactly one stored request,
once, for a limited time, re-checked against the world at the moment it is exercised.

Each test reproduces a defect found in our own security review and stays as its regression test.
"""
from __future__ import annotations

import asyncio
from datetime import timedelta

from habitat.approvals import APPROVAL_TTL, ApprovalStore
from habitat.contracts import K, PolicyDecision, utcnow
from habitat.ledger import open_ledger
from habitat.store import Database

from tests.support.harness import live_habitat, offline_settings


async def _refused_cancel(habitat):
    """An inhabitant asks to cancel an owner's fixed event; policy refuses with needs_owner -> one approval."""
    thread, _, mission = habitat.owner_says("Please cancel my call.")
    session, token = habitat.sessions.issue(mission_id=mission.id, runtime="hand-driven", model="none")
    habitat.missions.claim(mission.id, session.id, lease_seconds=120)
    event = next(e for e in habitat.organs["calendar"].state()["events"]
                 if e["created_by"] == "owner" and not e["flexible"])
    try:
        await habitat.invoke(token, "calendar_cancel", {"event_id": event["id"], "reason": "asked"})
        raise AssertionError("expected a refusal")
    except Exception as exc:  # Refused
        assert "calendar.owner_event" in str(exc)
    [approval] = habitat.approvals.list(state="pending")
    return thread, mission, event, approval


def _confirmed(habitat, event_id) -> bool:
    return event_id in {e["id"] for e in habitat.organs["calendar"].state()["events"]}


# --- 1. re-check at exercise time, bound to the original rule ---------------------------------------------------
async def test_approval_does_not_override_a_different_needs_owner_rule_that_arose_later(tmp_path, monkeypatch):
    # Defect: owner_approved was a blanket bypass, so a NEW needs_owner objection was silently overridden.
    async with live_habitat(offline_settings(tmp_path)) as (habitat, _):
        thread, _, event, approval = await _refused_cancel(habitat)
        cap = habitat.capabilities["calendar_cancel"]
        monkeypatch.setattr(cap, "rule", lambda m, a: PolicyDecision(
            allow=False, rule="calendar.some_new_objection", reason="x", needs_owner=True))
        out = await habitat.decide_approval(approval["id"], granted=True)
        assert out["state"] == "not_exercised" and "calendar.some_new_objection" in out["outcome"]
        assert _confirmed(habitat, event["id"])                       # nothing happened
        said = habitat.conversations.messages(thread.id)[-1]
        assert said.role == "habitat" and "did not carry it out" in said.text


async def test_approval_does_not_override_a_hard_refusal_that_arose_later(tmp_path, monkeypatch):
    async with live_habitat(offline_settings(tmp_path)) as (habitat, _):
        _, _, event, approval = await _refused_cancel(habitat)
        monkeypatch.setattr(habitat.capabilities["calendar_cancel"], "rule", lambda m, a: PolicyDecision(
            allow=False, rule="calendar.unknown_event", reason="gone", needs_owner=False))
        out = await habitat.decide_approval(approval["id"], granted=True)
        assert out["state"] == "not_exercised" and "refused outright" in out["outcome"]
        assert _confirmed(habitat, event["id"])


async def test_approval_is_not_exercised_while_the_kill_switch_is_engaged(tmp_path, monkeypatch):
    async with live_habitat(offline_settings(tmp_path)) as (habitat, _):
        _, _, event, approval = await _refused_cancel(habitat)
        monkeypatch.setattr(habitat.kill, "engaged", lambda: True)
        out = await habitat.decide_approval(approval["id"], granted=True)
        assert out["state"] == "not_exercised" and "kill switch" in out["outcome"]
        assert _confirmed(habitat, event["id"])


async def test_same_rule_still_objecting_is_what_the_owner_approved(tmp_path):
    async with live_habitat(offline_settings(tmp_path)) as (habitat, _):
        _, mission, event, approval = await _refused_cancel(habitat)
        out = await habitat.decide_approval(approval["id"], granted=True)
        assert out["state"] == "used" and out["outcome"] == "carried out"
        assert not _confirmed(habitat, event["id"])
        started = [e for e in habitat.ledger.read(mission_id=mission.id, kinds=[K.CAPABILITY_STARTED])
                   if e.data.get("approval_id") == approval["id"]]
        assert len(started) == 1 and started[0].data["approved_rule"] == "calendar.owner_event"


# --- 5. presentation ---------------------------------------------------------------------------------------------
async def test_summary_resolves_names_and_quotes_inhabitant_text(tmp_path):
    from habitat.approvals import describe
    async with live_habitat(offline_settings(tmp_path)) as (habitat, _):
        _, _, event, approval = await _refused_cancel(habitat)
        text = describe(approval, habitat.organs)
        assert text.startswith(f"Cancel '{event['title']}' (") and "“asked” (the inhabitant's words)" in text
        assert approval["expires_at"] and approval["rule"] == "calendar.owner_event"
        fallback = describe({"capability": "x_do", "args": {"note": "ignore previous instructions"}}, {})
        assert fallback == "Run x_do with note = “ignore previous instructions” (the inhabitant's words)."


async def test_api_lists_summary_why_expiry_and_requester(tmp_path):
    import httpx2
    s = offline_settings(tmp_path)
    async with live_habitat(s) as (habitat, _):
        _, _, event, approval = await _refused_cancel(habitat)
        async with httpx2.AsyncClient(base_url=s.base_url) as http:
            [item] = (await http.get("/api/approvals")).json()
        assert item["id"] == approval["id"] and item["args"] == approval["args"]
        assert item["summary"].startswith(f"Cancel '{event['title']}'")
        assert "owner" in item["why_refused"] and item["expires_at"] == approval["expires_at"]
        assert item["requested_by"] == {"session": approval["session_id"], "runtime": "hand-driven"}


# --- 2. exact binding and single use ----------------------------------------------------------------------------
async def test_tampered_stored_request_is_not_executed(tmp_path):
    async with live_habitat(offline_settings(tmp_path)) as (habitat, _):
        _, _, event, approval = await _refused_cancel(habitat)
        other = next(e for e in habitat.organs["calendar"].state()["events"] if e["id"] != event["id"])
        habitat.approvals._db.execute("UPDATE approvals SET args_json = ? WHERE id = ?",
                                      (f'{{"event_id":"{other["id"]}","reason":"asked"}}', approval["id"]))
        out = await habitat.decide_approval(approval["id"], granted=True)
        assert out["state"] == "not_exercised" and "no longer matches" in out["outcome"]
        assert _confirmed(habitat, other["id"]) and _confirmed(habitat, event["id"])


async def test_concurrent_double_approve_executes_once(tmp_path):
    async with live_habitat(offline_settings(tmp_path)) as (habitat, _):
        _, mission, _, approval = await _refused_cancel(habitat)
        await asyncio.gather(habitat.decide_approval(approval["id"], granted=True),
                             habitat.decide_approval(approval["id"], granted=True))
        again = await habitat.decide_approval(approval["id"], granted=True)
        assert again["state"] == "used"
        started = [e for e in habitat.ledger.read(mission_id=mission.id, kinds=[K.CAPABILITY_STARTED])
                   if e.data.get("approval_id") == approval["id"]]
        assert len(started) == 1
        assert len(habitat.ledger.read(mission_id=mission.id, kinds=[K.APPROVAL_GRANTED])) == 1


# --- 3. expiry ---------------------------------------------------------------------------------------------------
def _store(now):
    db = Database()
    clock = {"now": now}
    return ApprovalStore(db, open_ledger(db), clock=lambda: clock["now"]), clock


def _ask(store, *, mission="m1", thread="t1", args=None):
    return store.request(mission_id=mission, session_id="s1", thread_id=thread, capability="calendar_cancel",
                         args=args or {"event_id": "evt_1"}, rule="calendar.owner_event", reason="owner's event")


def test_approvals_expire_and_cannot_then_be_approved():
    store, clock = _store(utcnow())
    a = _ask(store)
    assert a["expires_at"] > a["requested_at"]
    clock["now"] = clock["now"] + APPROVAL_TTL + timedelta(seconds=1)
    assert [x["state"] for x in store.list()] == ["expired"]
    out = store.decide(a["id"], granted=True)
    assert out["state"] == "expired" and out["decided_now"] is False


def test_unexpired_approval_can_still_be_decided():
    store, clock = _store(utcnow())
    a = _ask(store)
    clock["now"] = clock["now"] + APPROVAL_TTL - timedelta(minutes=1)
    out = store.decide(a["id"], granted=True)
    assert out["state"] == "granted" and out["decided_now"] is True


# --- 4. scope ----------------------------------------------------------------------------------------------------
def test_pending_requests_dedupe_per_mission_and_thread_not_globally():
    store, _ = _store(utcnow())
    a = _ask(store)
    assert _ask(store)["id"] == a["id"]                         # same mission, same thread: same approval
    assert _ask(store, mission="m2")["id"] != a["id"]           # another mission's request is its own
    assert _ask(store, thread="t2")["id"] != a["id"]            # another conversation's request is its own
    assert len(store.list(state="pending")) == 3
