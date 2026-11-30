"""Offline tests for the experimental Google connector. Every HTTP call goes to a fake httpx2 transport."""
from __future__ import annotations

import json
import threading
import urllib.request
from datetime import datetime, timezone
from http.server import HTTPServer
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import httpx2
import pytest

from habitat.google_connect import SCOPES, GoogleAuth, GoogleAuthError, connectors
from habitat.google_connect.auth import authorize_url, make_pkce, parse_redirect, wait_for_redirect
from habitat.ledger import open_ledger
from habitat.store import Database

CID = "cid-canary-123.apps.example"
CS = "cs-canary-zz9"
AT1, AT2, RT = "at-canary-one", "at-canary-two", "rt-canary-rrr"
NOW = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
TITLE = "Dentist-canary-title"


class Fake:
    """Route table for the fake transport; records every request."""

    def __init__(self):
        self.requests: list[httpx2.Request] = []
        self.token_responses: list[tuple[int, dict]] = []
        self.events_pages: list[dict] = []
        self.event_status: list[int] = []
        self.lists: dict = {"items": []}
        self.tasks: dict[str, dict] = {}
        self.revoke_status = 200

    def handler(self, req: httpx2.Request) -> httpx2.Response:
        self.requests.append(req)
        url = str(req.url)
        if url.startswith("https://oauth2.googleapis.com/token"):
            code, body = self.token_responses.pop(0)
            return httpx2.Response(code, json=body)
        if url.startswith("https://oauth2.googleapis.com/revoke"):
            return httpx2.Response(self.revoke_status)
        if "/calendar/v3/calendars/primary/events" in url:
            if self.event_status:
                code = self.event_status.pop(0)
                if code != 200:
                    return httpx2.Response(code, json={"error": {"message": "nope " + AT1}})
            pt = req.url.params.get("pageToken")
            idx = int(pt) if pt else 0
            return httpx2.Response(200, json=self.events_pages[idx])
        if url.startswith("https://tasks.googleapis.com/tasks/v1/users/@me/lists"):
            return httpx2.Response(200, json=self.lists)
        if url.startswith("https://tasks.googleapis.com/tasks/v1/lists/"):
            lid = req.url.path.split("/")[4]
            return httpx2.Response(200, json=self.tasks[lid])
        return httpx2.Response(404)


@pytest.fixture
def fake():
    return Fake()


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_ID", CID)
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_SECRET", CS)


def make(tmp_path, fake, clock=lambda: 1000.0):
    db = Database()
    ledger = open_ledger(db)
    client = httpx2.Client(transport=httpx2.MockTransport(fake.handler))
    hab = SimpleNamespace(settings=SimpleNamespace(home=tmp_path), db=db, ledger=ledger)
    cal, tasks = connectors(hab, http_client=client)
    cal.backend.now = lambda: NOW
    cal.backend.auth._clock = clock
    return cal, tasks, ledger


def store_token(cal, expires_at=10_000.0):
    cal.backend.auth.store.save({"access_token": AT1, "refresh_token": RT, "expires_at": expires_at})


def secrets_absent(text: str):
    for s in (AT1, AT2, RT, CS):
        assert s not in text


# --- auth -------------------------------------------------------------------------------------------------------

def test_authorize_url_has_pkce_and_exactly_two_readonly_scopes():
    verifier, challenge = make_pkce()
    assert 43 <= len(verifier) <= 128
    url = authorize_url(CID, "http://127.0.0.1:5555/", "st8", challenge)
    q = parse_qs(urlparse(url).query)
    assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert q["scope"][0].split(" ") == list(SCOPES)
    assert set(SCOPES) == {"https://www.googleapis.com/auth/calendar.readonly",
                           "https://www.googleapis.com/auth/tasks.readonly"}
    assert q["code_challenge_method"] == ["S256"]
    assert q["code_challenge"] == [challenge] and "=" not in challenge
    assert q["redirect_uri"] == ["http://127.0.0.1:5555/"] and q["state"] == ["st8"]
    assert CS not in url


def test_state_mismatch_rejected():
    with pytest.raises(GoogleAuthError, match="state mismatch"):
        parse_redirect("/?code=abc&state=evil", "good")
    assert parse_redirect("/?code=abc&state=good", "good") == "abc"
    with pytest.raises(GoogleAuthError):
        parse_redirect("/?error=access_denied&state=good", "good")


def test_loopback_server_single_request():
    server = HTTPServer(("127.0.0.1", 0), lambda *a: None)
    port = server.server_address[1]
    t = threading.Thread(target=lambda: urllib.request.urlopen(f"http://127.0.0.1:{port}/?code=c1&state=s1", timeout=5).read())
    t.start()
    try:
        assert wait_for_redirect(server, "s1", timeout_s=5) == "c1"
    finally:
        t.join()
        server.server_close()


def test_loopback_timeout():
    server = HTTPServer(("127.0.0.1", 0), lambda *a: None)
    try:
        with pytest.raises(GoogleAuthError, match="timed out"):
            wait_for_redirect(server, "s1", timeout_s=0.1)
    finally:
        server.server_close()


def test_code_exchange_stores_token_and_hides_secrets(tmp_path, fake, env):
    fake.token_responses.append((200, {"access_token": AT1, "refresh_token": RT, "expires_in": 3600}))
    cal, tasks, ledger = make(tmp_path, fake)
    auth = cal.backend.auth
    auth.exchange_code("code-1", "v" * 50, "http://127.0.0.1:1/")
    sent = parse_qs(fake.requests[0].content.decode())
    assert sent["grant_type"] == ["authorization_code"] and sent["code_verifier"] == ["v" * 50]
    stored = json.loads((tmp_path / "connections" / "google.json").read_text(encoding="utf-8"))
    assert stored["access_token"] == AT1 and stored["refresh_token"] == RT
    secrets_absent(repr(auth) + repr(cal) + repr(cal.backend) + repr(auth.store))
    secrets_absent(json.dumps(cal.info()) + json.dumps(tasks.info()))
    secrets_absent(json.dumps([e.model_dump(mode="json") for e in ledger.read()]))


def test_exchange_failure_message_is_not_secret(tmp_path, fake, env):
    fake.token_responses.append((400, {"error": "invalid_grant", "echo": CS}))
    cal, _, _ = make(tmp_path, fake)
    with pytest.raises(GoogleAuthError) as ei:
        cal.backend.auth.exchange_code("c", "v" * 50, "http://127.0.0.1:1/")
    secrets_absent(str(ei.value))
    assert not cal.backend.auth.store.present()


def test_refresh_on_expiry(tmp_path, fake, env):
    fake.token_responses.append((200, {"access_token": AT2, "expires_in": 3600}))
    fake.events_pages = [{"items": []}]
    cal, _, _ = make(tmp_path, fake, clock=lambda: 50_000.0)
    store_token(cal, expires_at=100.0)
    assert cal.act("sync", {})["ok"]
    sent = parse_qs(fake.requests[0].content.decode())
    assert sent["grant_type"] == ["refresh_token"] and sent["refresh_token"] == [RT]
    assert fake.requests[1].headers["Authorization"] == f"Bearer {AT2}"
    assert cal.backend.auth.store.load()["refresh_token"] == RT  # kept when Google omits it


def test_401_refreshes_once_then_fails(tmp_path, fake, env):
    fake.token_responses += [(200, {"access_token": AT2, "expires_in": 3600})]
    fake.event_status = [401, 401]
    fake.events_pages = [{"items": []}]
    cal, _, ledger = make(tmp_path, fake)
    store_token(cal)
    res = cal.act("sync", {})
    assert not res["ok"] and "401" in res["error"]
    info = cal.info()
    assert info["status"] == "error" and "401" in info["detail"]["Last error"]
    secrets_absent(json.dumps(res) + json.dumps(info) + json.dumps([e.data for e in ledger.read()], default=str))


@pytest.mark.parametrize("code,word", [(403, "403"), (429, "429")])
def test_403_429_clear_errors(tmp_path, fake, env, code, word):
    fake.event_status = [code]
    cal, _, _ = make(tmp_path, fake)
    store_token(cal)
    res = cal.act("sync", {})
    assert not res["ok"] and word in res["error"]
    secrets_absent(res["error"])


def test_timeout_is_clean_error(tmp_path, env):
    def boom(req):
        raise httpx2.ReadTimeout("slow", request=req)
    fake = SimpleNamespace(handler=boom)
    cal, _, _ = make(tmp_path, fake)
    store_token(cal)
    res = cal.act("sync", {})
    assert not res["ok"] and "timed out" in res["error"]


# --- calendar sync -----------------------------------------------------------------------------------------------

def ev(i, **kw):
    base = {"id": f"e{i}", "summary": f"{TITLE}-{i}", "status": "confirmed",
            "start": {"dateTime": "2026-12-01T09:00:00+01:00"}, "end": {"dateTime": "2026-12-01T10:00:00+01:00"}}
    base.update(kw)
    return base


def test_sync_pagination_dedupe_timezones_allday(tmp_path, fake, env):
    fake.events_pages = [
        {"items": [ev(1), ev(2, start={"date": "2026-12-05"}, end={"date": "2026-12-06"})], "nextPageToken": "1"},
        {"items": [ev(1, summary="renamed"), {"no": "id"},
                   ev(3, start={"dateTime": "2026-12-02T09:00:00", "timeZone": "America/New_York"},
                      end={"dateTime": "2026-12-02T10:00:00", "timeZone": "America/New_York"})]},
    ]
    cal, _, ledger = make(tmp_path, fake)
    store_token(cal)
    res = cal.act("sync", {})
    assert res["ok"] and res["events"] == 3 and res["skipped"] == 1
    first = fake.requests[0].url.params
    assert first["singleEvents"] == "true" and first["orderBy"] == "startTime"
    assert first["timeMin"] == "2026-11-30T12:00:00Z" and first["timeMax"] == "2026-12-30T12:00:00Z"
    assert fake.requests[1].url.params["pageToken"] == "1"
    items = {i["external_id"]: i for i in cal.items("calendar")}
    assert items["e1"]["start"] == "2026-12-01T08:00:00Z" and items["e1"]["title"] == "renamed"
    assert items["e2"]["all_day"] is True and items["e2"]["start"] == "2026-12-05"
    assert items["e3"]["start"] == "2026-12-02T14:00:00Z"
    info = cal.info()
    assert info["status"] == "experimental" and info["detail"]["Mirrored events"] == 3
    assert "never run against a live Google account" in info["summary"]
    assert "not yet served to inhabitants" in info["summary"]
    blob = json.dumps(info) + json.dumps([e.model_dump(mode="json") for e in ledger.read()])
    assert TITLE not in blob and "renamed" not in blob
    secrets_absent(blob)
    notes = [e for e in ledger.read() if e.kind == "habitat.note"]
    assert notes[-1].actor == "owner" and notes[-1].data["events"] == 3


def test_resync_updates_and_removes_cancelled(tmp_path, fake, env):
    fake.events_pages = [{"items": [ev(1), ev(2)]}]
    cal, _, _ = make(tmp_path, fake)
    store_token(cal)
    cal.act("sync", {})
    fake.events_pages = [{"items": [ev(1, summary="moved"), ev(2, status="cancelled")]}]
    res = cal.act("sync", {})
    assert res["removed"] == 1 and res["cancelled_upstream"] == 1
    assert [i["external_id"] for i in cal.items("calendar")] == ["e1"]
    assert cal.items("calendar")[0]["title"] == "moved"


def test_forget_clears_mirror(tmp_path, fake, env):
    fake.events_pages = [{"items": [ev(1)]}]
    cal, _, _ = make(tmp_path, fake)
    store_token(cal)
    cal.act("sync", {})
    assert cal.act("forget", {}) == {"ok": True, "removed": 1}
    assert cal.items("calendar") == [] and cal.info()["last_sync"] is None


# --- tasks -------------------------------------------------------------------------------------------------------

def test_tasks_sync(tmp_path, fake, env):
    fake.lists = {"items": [{"id": "L1", "title": "Inbox"}, {"id": "L2", "title": "Lab"}]}
    fake.tasks = {
        "L1": {"items": [{"id": "t1", "title": TITLE, "due": "2026-12-03T00:00:00.000Z", "status": "needsAction"},
                         {"id": "t2", "title": "x", "deleted": True}, "garbage"]},
        "L2": {"items": [{"id": "t3", "title": "Order reagents", "status": "completed"}]},
    }
    _, tasks, ledger = make(tmp_path, fake)
    store_token(tasks)
    res = tasks.act("sync", {})
    assert res["ok"] and res["tasks"] == 2 and res["lists"] == 2 and res["skipped"] == 1
    got = {t["external_id"]: t for t in tasks.items("tasks")}
    assert got["t1"]["due"] == "2026-12-03" and got["t1"]["list_name"] == "Inbox"
    assert got["t3"]["due"] is None and got["t3"]["status"] == "completed"
    info = tasks.info()
    assert info["territory"] == "tasks" and info["detail"]["Mirrored tasks"] == 2
    assert TITLE not in json.dumps(info) + json.dumps([e.data for e in ledger.read()], default=str)


# --- status ------------------------------------------------------------------------------------------------------

def test_status_transitions(tmp_path, fake, monkeypatch):
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_SECRET", raising=False)
    cal, _, _ = make(tmp_path, fake)
    i = cal.info()
    assert i["status"] == "available" and len(i["requires"]) == 2 and i["access"] == "none"
    assert "GOOGLE_OAUTH_CLIENT_ID" in i["requires"][0]
    assert set(i) == {"name", "title", "territory", "status", "access", "summary", "detail", "requires",
                      "last_sync", "simulated", "actions"}
    assert i["simulated"] is False and not cal.act("sync", {})["ok"]

    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_ID", CID)
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_SECRET", CS)
    cal, _, _ = make(tmp_path, fake)
    i = cal.info()
    assert i["status"] == "available" and i["requires"] == [
        "Run: python -m habitat.google_connect connect --home <home> and consent in your browser"]
    store_token(cal)
    i = cal.info()
    assert i["status"] == "experimental" and i["access"] == "read" and i["requires"] == []
    assert [a["name"] for a in i["actions"]] == ["sync", "forget"]
    secrets_absent(json.dumps(i))


def test_disconnect_revokes_and_deletes(tmp_path, fake, env):
    cal, _, _ = make(tmp_path, fake)
    store_token(cal)
    assert cal.backend.auth.disconnect() is True
    assert parse_qs(fake.requests[0].content.decode())["token"] == [RT]
    assert str(fake.requests[0].url).startswith("https://oauth2.googleapis.com/revoke")
    assert not (tmp_path / "connections" / "google.json").exists()
    assert cal.info()["status"] == "available"


def test_cli_status_prints_no_secrets(tmp_path, env, capsys):
    from habitat.google_connect.__main__ import main
    GoogleAuth(tmp_path, client_id=CID, client_secret=CS).store.save({"access_token": AT1, "refresh_token": RT})
    assert main(["status", "--home", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "token stored:      True" in out
    secrets_absent(out)
