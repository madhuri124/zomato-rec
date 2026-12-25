"""Shared pytest fixtures — offline only (no HF / no live LLM)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from zomato_rec.data.loader import clear_cache

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
FIXTURE_PARQUET = FIXTURES_DIR / "restaurants_fixture.parquet"


@pytest.fixture()
def fixture_frame() -> pd.DataFrame:
    clear_cache()
    frame = pd.read_parquet(FIXTURE_PARQUET)
    assert not frame.empty
    return frame


@pytest.fixture(autouse=True)
def _clear_loader_cache() -> None:
    clear_cache()
    yield
    clear_cache()
