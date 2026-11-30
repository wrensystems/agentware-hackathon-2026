"""The console: a live view of the ledger plus one kill switch. See ``routes.create_console_routes``."""
from .routes import create_console_routes

__all__ = ["create_console_routes"]
