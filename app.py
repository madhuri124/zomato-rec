"""Vercel / local ASGI entrypoint.

Vercel looks for a top-level ``app`` in this file.
Local: ``uvicorn app:app --reload``
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if SRC.is_dir() and str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from zomato_rec.app.api import app as fastapi_app  # noqa: E402

# Keep a top-level assignment so Vercel AST detection always sees ``app``.
app = fastapi_app

__all__ = ["app"]
