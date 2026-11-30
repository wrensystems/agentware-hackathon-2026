"""Responsibilities: standing jobs the habitat can be charged with.

Each module exposes ``build(...) -> Responsibility``. The core knows nothing about any particular one; the
composition root registers them with the mission service.
"""
