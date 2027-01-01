"""Alternate Vercel FastAPI entrypoint.

Vercel also scans ``main.py`` in the project root.
"""

from app import app

__all__ = ["app"]
