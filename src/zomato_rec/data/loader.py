"""Load the processed restaurant store for filtering and UI meta."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from zomato_rec.config import DATA_PATH, REQUIRED_RESTAURANT_COLUMNS

_cached_frame: pd.DataFrame | None = None
_cached_mtime_ns: int | None = None
_cached_path: Path | None = None


class DataLoadError(RuntimeError):
    """Raised when the processed restaurant store cannot be used."""


def clear_cache() -> None:
    """Drop the in-memory DataFrame cache (e.g. after re-ingest)."""
    global _cached_frame, _cached_mtime_ns, _cached_path
    _cached_frame = None
    _cached_mtime_ns = None
    _cached_path = None


def _validate_columns(frame: pd.DataFrame, path: Path) -> None:
    missing = [col for col in REQUIRED_RESTAURANT_COLUMNS if col not in frame.columns]
    if missing:
        raise DataLoadError(
            f"Processed data at {path.resolve()} is missing columns {missing}. "
            "Re-run: python scripts/ingest.py"
        )


def load_restaurants(
    path: Path | None = None,
    *,
    use_cache: bool = True,
) -> pd.DataFrame:
    """
    Load processed restaurants from Parquet (or CSV fallback).

    Raises DataLoadError with an ingest hint when the file is missing/empty/invalid.
    """
    global _cached_frame, _cached_mtime_ns, _cached_path

    data_path = Path(path) if path is not None else Path(DATA_PATH)
    resolved = data_path.resolve()

    if not data_path.exists():
        raise DataLoadError(
            f"Processed restaurant file not found: {resolved}. "
            "Run: python scripts/ingest.py"
        )

    mtime_ns = data_path.stat().st_mtime_ns
    if (
        use_cache
        and _cached_frame is not None
        and _cached_path == resolved
        and _cached_mtime_ns == mtime_ns
    ):
        return _cached_frame.copy()

    try:
        if data_path.suffix.lower() == ".csv":
            frame = pd.read_csv(data_path)
        else:
            frame = pd.read_parquet(data_path)
    except Exception as exc:  # noqa: BLE001 — surface as DataLoadError
        raise DataLoadError(
            f"Failed to read processed data at {resolved}: {exc}. "
            "Re-run: python scripts/ingest.py"
        ) from exc

    if frame.empty:
        raise DataLoadError(
            f"Processed restaurant file is empty: {resolved}. "
            "Re-run: python scripts/ingest.py"
        )

    _validate_columns(frame, data_path)

    if use_cache:
        _cached_frame = frame
        _cached_mtime_ns = mtime_ns
        _cached_path = resolved
        return frame.copy()
    return frame


def list_locations(frame: pd.DataFrame | None = None, *, limit: int = 50) -> list[str]:
    """Return sample location strings (localities + cities) for UI dropdowns."""
    data = frame if frame is not None else load_restaurants()
    locations = (
        pd.concat([data["location"].astype(str), data["city"].dropna().astype(str)])
        .map(lambda v: v.strip())
        .loc[lambda s: s.str.len() > 0]
        .drop_duplicates()
        .sort_values()
    )
    return locations.head(limit).tolist()


def list_cuisines(frame: pd.DataFrame | None = None, *, limit: int = 50) -> list[str]:
    """Return sample cuisine tokens for UI dropdowns."""
    data = frame if frame is not None else load_restaurants()
    tokens: list[str] = []
    for value in data["cuisines"].tolist():
        if value is None:
            continue
        if isinstance(value, str):
            if value.strip():
                tokens.append(value.strip())
            continue
        items = value.tolist() if hasattr(value, "tolist") else value
        if isinstance(items, (list, tuple)):
            tokens.extend(str(item).strip() for item in items if str(item).strip())
        elif str(items).strip():
            tokens.append(str(items).strip())
    unique = sorted({token for token in tokens}, key=str.casefold)
    return unique[:limit]
