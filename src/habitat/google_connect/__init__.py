"""Optional, read-only Google Calendar and Google Tasks connector (EXPERIMENTAL).

Implemented and tested against recorded response shapes with fake transports; never run against a live Google
account as of this version. See docs/GOOGLE.md.
"""
from .auth import SCOPES, GoogleAuth, GoogleAuthError
from .connector import GoogleBackend, GoogleConnector, SyncError, connectors

__all__ = ["SCOPES", "GoogleAuth", "GoogleAuthError", "GoogleBackend", "GoogleConnector", "SyncError", "connectors"]
