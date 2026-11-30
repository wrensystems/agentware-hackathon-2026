"""OAuth 2.0 for installed apps (authorization code + PKCE S256 + loopback redirect), read-only scopes.

EXPERIMENTAL: implemented and tested against recorded response shapes with fake transports; never run against
a live Google account. Tokens and the client secret never leave this module except in the HTTP bodies sent to
Google's token endpoints; they are not logged, not put in exceptions, and not returned by any ``info``.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlencode, urlparse

import httpx2

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
SCOPES = (
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/tasks.readonly",
)
# Names of the environment variables the owner sets (names only; no values live in the repository).
CLIENT_ENV_VARS = ("GOOGLE_OAUTH_CLIENT_ID", "GOOGLE_OAUTH_CLIENT_SECRET")
ENV_ID, ENV_SECRET = CLIENT_ENV_VARS
TIMEOUT_S = 20.0


class GoogleAuthError(Exception):
    """A non-secret, human-readable reason. Never constructed from a response body."""


def token_path(home: Path) -> Path:
    return Path(home) / "connections" / "google.json"


def make_pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:96]
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def authorize_url(client_id: str, redirect_uri: str, state: str, challenge: str) -> str:
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "access_type": "offline",
        "prompt": "consent",
    }
    return AUTH_URL + "?" + urlencode(params)


def parse_redirect(path: str, expected_state: str) -> str:
    """Return the authorization code from a loopback redirect path, or raise."""
    q = parse_qs(urlparse(path).query)
    state = (q.get("state") or [""])[0]
    if not secrets.compare_digest(state, expected_state):
        raise GoogleAuthError("state mismatch on the loopback redirect; consent rejected")
    if "error" in q:
        raise GoogleAuthError(f"consent was not granted ({q['error'][0][:60]})")
    code = (q.get("code") or [""])[0]
    if not code:
        raise GoogleAuthError("the loopback redirect carried no authorization code")
    return code


def wait_for_redirect(server: HTTPServer, expected_state: str, timeout_s: float = 300.0) -> str:
    """Serve exactly one request on ``server`` and return the code (state checked)."""
    captured: dict[str, str] = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            captured["path"] = self.path
            body = b"Cognitive Habitat: you can close this tab and return to the terminal."
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a: Any) -> None:  # never log the query string (it carries the code)
            pass

    server.RequestHandlerClass = Handler
    server.timeout = timeout_s
    server.handle_request()
    if "path" not in captured:
        raise GoogleAuthError("timed out waiting for the browser redirect")
    return parse_redirect(captured["path"], expected_state)


class TokenStore:
    def __init__(self, home: Path):
        self.path = token_path(home)

    def __repr__(self) -> str:
        return f"TokenStore(present={self.present()})"

    def present(self) -> bool:
        return self.path.is_file()

    def load(self) -> dict[str, Any] | None:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def save(self, tok: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        # Owner-only on POSIX. On Windows the mode bits are largely ignored; the file inherits the ACL of the
        # habitat home directory (see docs/GOOGLE.md).
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(tok, fh)
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, self.path)

    def delete(self) -> None:
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass


class GoogleAuth:
    def __init__(
        self,
        home: Path,
        *,
        client_id: str | None,
        client_secret: str | None,
        http_client: httpx2.Client | None = None,
        clock: Callable[[], float] = time.time,
    ):
        self.home = Path(home)
        self._client_id = client_id or None
        self._client_secret = client_secret or None
        self._http = http_client
        self._clock = clock
        self.store = TokenStore(self.home)

    @classmethod
    def from_env(cls, home: Path, **kw: Any) -> "GoogleAuth":
        return cls(home, client_id=os.environ.get(ENV_ID), client_secret=os.environ.get(ENV_SECRET), **kw)

    def __repr__(self) -> str:
        return f"GoogleAuth(client_configured={self.client_configured}, token_present={self.store.present()})"

    @property
    def client_configured(self) -> bool:
        return bool(self._client_id and self._client_secret)

    def http(self) -> httpx2.Client:
        if self._http is None:
            self._http = httpx2.Client(timeout=TIMEOUT_S)
        return self._http

    def _post_token(self, data: dict[str, str]) -> dict[str, Any]:
        try:
            r = self.http().post(TOKEN_URL, data=data)
        except httpx2.TimeoutException:
            raise GoogleAuthError("timed out contacting the Google token endpoint") from None
        except httpx2.HTTPError:
            raise GoogleAuthError("could not reach the Google token endpoint") from None
        if r.status_code != 200:
            raise GoogleAuthError(f"the Google token endpoint refused the request (HTTP {r.status_code})")
        try:
            body = r.json()
        except ValueError:
            raise GoogleAuthError("the Google token endpoint returned a malformed response") from None
        if not isinstance(body, dict) or not body.get("access_token"):
            raise GoogleAuthError("the Google token endpoint returned no access token")
        return body

    def _record(self, body: dict[str, Any], previous_refresh: str | None = None) -> dict[str, Any]:
        tok = {
            "access_token": body["access_token"],
            "refresh_token": body.get("refresh_token") or previous_refresh,
            "expires_at": self._clock() + float(body.get("expires_in", 3600)),
            "scope": body.get("scope", " ".join(SCOPES)),
            "obtained_at": datetime.now(timezone.utc).isoformat(),
        }
        self.store.save(tok)
        return tok

    def exchange_code(self, code: str, verifier: str, redirect_uri: str) -> None:
        if not self.client_configured:
            raise GoogleAuthError(f"{ENV_ID} and {ENV_SECRET} are not set")
        body = self._post_token({
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": verifier,
            "redirect_uri": redirect_uri,
            "client_id": self._client_id or "",
            "client_secret": self._client_secret or "",
        })
        self._record(body)

    def refresh(self) -> str:
        tok = self.store.load()
        if not tok or not tok.get("refresh_token"):
            raise GoogleAuthError("no refresh token stored; run the connect command again")
        if not self.client_configured:
            raise GoogleAuthError(f"{ENV_ID} and {ENV_SECRET} are not set")
        body = self._post_token({
            "grant_type": "refresh_token",
            "refresh_token": tok["refresh_token"],
            "client_id": self._client_id or "",
            "client_secret": self._client_secret or "",
        })
        return self._record(body, tok["refresh_token"])["access_token"]

    def access_token(self) -> str:
        tok = self.store.load()
        if not tok:
            raise GoogleAuthError("not connected; run the connect command")
        if float(tok.get("expires_at", 0)) - 60 <= self._clock():
            return self.refresh()
        return str(tok["access_token"])

    def disconnect(self) -> bool:
        """Revoke (best effort) and delete the token file. Returns whether revocation was confirmed."""
        tok = self.store.load() or {}
        revoked = False
        secret = tok.get("refresh_token") or tok.get("access_token")
        if secret:
            try:
                r = self.http().post(REVOKE_URL, data={"token": secret})
                revoked = r.status_code == 200
            except httpx2.HTTPError:
                revoked = False
        self.store.delete()
        return revoked
