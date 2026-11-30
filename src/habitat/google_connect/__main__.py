"""Owner-only terminal commands: connect, disconnect, status. Consent never goes through the HTTP API.

    python -m habitat.google_connect connect --home <home>
    python -m habitat.google_connect disconnect --home <home>
    python -m habitat.google_connect status --home <home>
"""
from __future__ import annotations

import argparse
import secrets
import sys
from http.server import HTTPServer
from pathlib import Path

from .auth import ENV_ID, ENV_SECRET, GoogleAuth, GoogleAuthError, authorize_url, make_pkce, wait_for_redirect


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m habitat.google_connect",
                                description="Experimental read-only Google connector (never run against live Google).")
    p.add_argument("command", choices=["connect", "disconnect", "status"])
    p.add_argument("--home", required=True, type=Path, help="the habitat's state directory")
    p.add_argument("--timeout", type=float, default=300.0, help="seconds to wait for the browser redirect")
    a = p.parse_args(argv)
    auth = GoogleAuth.from_env(a.home)

    if a.command == "status":
        print(f"client configured: {auth.client_configured}")
        print(f"token stored:      {auth.store.present()} ({auth.store.path})")
        print("note: experimental; never run against a live Google account")
        return 0

    if a.command == "disconnect":
        if not auth.store.present():
            print("not connected; nothing to do")
            return 0
        revoked = auth.disconnect()
        print("token revoked at Google" if revoked else "could not confirm revocation at Google")
        print("local token file deleted")
        return 0

    if not auth.client_configured:
        print(f"set {ENV_ID} and {ENV_SECRET} first (see docs/GOOGLE.md)", file=sys.stderr)
        return 2
    server = HTTPServer(("127.0.0.1", 0), lambda *x: None)  # handler replaced in wait_for_redirect
    try:
        redirect_uri = f"http://127.0.0.1:{server.server_address[1]}/"
        verifier, challenge = make_pkce()
        state = secrets.token_urlsafe(24)
        print("Open this URL in your browser and consent (read-only Calendar and Tasks):\n")
        print(authorize_url(auth._client_id or "", redirect_uri, state, challenge))
        print(f"\nWaiting up to {int(a.timeout)}s for the redirect to {redirect_uri} ...")
        code = wait_for_redirect(server, state, a.timeout)
        auth.exchange_code(code, verifier, redirect_uri)
    except GoogleAuthError as e:
        print(f"connect failed: {e}", file=sys.stderr)
        return 1
    finally:
        server.server_close()
    print(f"connected; token stored at {auth.store.path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
