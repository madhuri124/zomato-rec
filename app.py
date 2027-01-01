"""Vercel / local ASGI entrypoint.

Vercel loads the top-level ``app`` object from this file.
Local: ``uvicorn app:app --reload``
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if SRC.is_dir() and str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from zomato_rec.app.api import app  # noqa: E402

__all__ = ["app"]
