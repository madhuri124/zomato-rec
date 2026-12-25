"""Load, clean, and persist the Hugging Face Zomato restaurant dataset."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import pandas as pd
from datasets import load_dataset

from zomato_rec.config import (
    DEFAULT_CITY,
    HF_DATASET_ID,
    MAX_CUISINE_TOKEN_LEN,
    MAX_LOCATION_LEN,
    MAX_NAME_LEN,
    PROCESSED_DIR,
    RAW_DIR,
    SCHEMA_PATH,
    budget_band_for_cost,
    validate_budget_thresholds,
)
from zomato_rec.models import Restaurant

# Explicit HF column → internal field mapping (architecture: keep mapping in code).
HF_COLUMN_MAP: dict[str, str] = {
    "name": "name",
    "location": "location",
    "listed_in(city)": "listed_area",
    "cuisines": "cuisines_raw",
    "rate": "rate_raw",
    "approx_cost(for two people)": "cost_raw",
    "votes": "votes",
    "address": "address",
    "url": "url",
}

REQUIRED_HF_COLUMNS = (
    "name",
    "location",
    "cuisines",
    "rate",
    "approx_cost(for two people)",
    "votes",
)

NA_STRINGS = {
    "",
    "-",
    "na",
    "n/a",
    "none",
    "null",
    "nan",
    "new",
    "unrated",
}


def _is_na_string(value: object) -> bool:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return True
    if not isinstance(value, str):
        return False
    return value.strip().lower() in NA_STRINGS


def parse_rating(value: object) -> float | None:
    """Parse ratings like '4.1/5', '4.1', 'NEW', '-' into a float or None."""
    if _is_na_string(value):
        return None
    text = str(value).strip()
    if "/" in text:
        text = text.split("/", 1)[0].strip()
    try:
        rating = float(text)
    except ValueError:
        return None
    if rating < 0 or rating > 5:
        return None
    return rating


def parse_cost(value: object) -> float | None:
    """Parse costs like '800', '1,200', 'Rs. 500' into a float or None."""
    if _is_na_string(value):
        return None
    text = str(value).strip()
    text = re.sub(r"(?i)rs\.?\s*", "", text)
    text = text.replace(",", "").strip()
    match = re.search(r"\d+(?:\.\d+)?", text)
    if not match:
        return None
    cost = float(match.group(0))
    if cost <= 0 or cost > 100_000:
        return None
    return cost


def parse_cuisines(value: object) -> list[str]:
    """Split multi-cuisine strings into normalized tokens."""
    if _is_na_string(value):
        return []
    text = str(value)
    parts = re.split(r"[,|/]+", text)
    cuisines: list[str] = []
    seen: set[str] = set()
    for part in parts:
        token = re.sub(r"\s+", " ", part).strip()
        if not token or _is_na_string(token):
            continue
        token = token[:MAX_CUISINE_TOKEN_LEN]
        key = token.casefold()
        if key in seen:
            continue
        seen.add(key)
        cuisines.append(token)
    return cuisines


def stable_restaurant_id(name: str, location: str, address: str, approx_cost: float | None) -> str:
    """Deterministic id from natural key fields (stable across re-ingest)."""
    cost_key = "" if approx_cost is None else f"{approx_cost:.2f}"
    payload = f"{name.casefold()}|{location.casefold()}|{address.casefold()}|{cost_key}"
    digest = hashlib.sha1(payload.encode("utf-8")).hexdigest()[:12]
    return f"rest_{digest}"


def load_hf_dataframe(dataset_id: str = HF_DATASET_ID) -> pd.DataFrame:
    """Download/load the HF dataset and return a pandas DataFrame."""
    dataset = load_dataset(dataset_id, split="train")
    frame = dataset.to_pandas()
    missing = [col for col in REQUIRED_HF_COLUMNS if col not in frame.columns]
    if missing:
        raise ValueError(
            "Hugging Face dataset is missing required columns: "
            f"{missing}. Found columns: {list(frame.columns)}"
        )
    return frame


def clean_restaurants(raw: pd.DataFrame) -> pd.DataFrame:
    """Map HF rows → internal schema, clean, dedupe, assign budget bands."""
    validate_budget_thresholds()

    working = pd.DataFrame()
    working["name"] = raw["name"].map(
        lambda v: None if _is_na_string(v) else str(v).strip()[:MAX_NAME_LEN]
    )
    working["location"] = raw["location"].map(
        lambda v: None if _is_na_string(v) else str(v).strip()[:MAX_LOCATION_LEN]
    )
    working["address"] = raw.get("address", pd.Series([None] * len(raw))).map(
        lambda v: "" if _is_na_string(v) else str(v).strip()
    )
    working["rating"] = raw["rate"].map(parse_rating)
    working["approx_cost"] = raw["approx_cost(for two people)"].map(parse_cost)
    working["cuisines"] = raw["cuisines"].map(parse_cuisines)
    working["votes"] = pd.to_numeric(raw["votes"], errors="coerce")
    working["city"] = DEFAULT_CITY

    before = len(working)
    usable = working.dropna(subset=["name", "location", "rating"]).copy()
    dropped = before - len(usable)
    if dropped:
        print(f"Dropped {dropped} rows missing name, location, or rating")

    if usable.empty:
        raise RuntimeError("0 usable restaurants after cleaning — aborting ingest")

    usable["budget_band"] = usable["approx_cost"].map(budget_band_for_cost)
    usable["votes"] = usable["votes"].fillna(0).astype(int)

    # Prefer higher-vote row when near-duplicates share name + location + cost.
    usable["_dedupe_cost"] = usable["approx_cost"].fillna(-1)
    usable = usable.sort_values("votes", ascending=False)
    usable = usable.drop_duplicates(
        subset=["name", "location", "_dedupe_cost"],
        keep="first",
    )
    usable = usable.drop(columns=["_dedupe_cost"])

    # Avoid itertuples(): column "name" clashes with the namedtuple type name.
    usable["id"] = [
        stable_restaurant_id(
            str(row["name"]),
            str(row["location"]),
            str(row["address"]),
            None if pd.isna(row["approx_cost"]) else float(row["approx_cost"]),
        )
        for _, row in usable.iterrows()
    ]
    # If hash collides after dedupe, keep highest votes.
    usable = usable.sort_values("votes", ascending=False).drop_duplicates(
        subset=["id"], keep="first"
    )

    usable = usable[
        [
            "id",
            "name",
            "location",
            "city",
            "cuisines",
            "rating",
            "approx_cost",
            "budget_band",
            "votes",
        ]
    ].reset_index(drop=True)

    return usable


def validate_sample_rows(frame: pd.DataFrame, sample_size: int = 20) -> int:
    """Validate sample rows against the Restaurant model; return ok count."""
    ok = 0
    for record in frame.head(sample_size).to_dict(orient="records"):
        Restaurant.model_validate(record)
        ok += 1
    return ok


def write_schema(path: Path, row_count: int) -> None:
    """Write schema.json describing columns and budget thresholds."""
    from zomato_rec import config

    schema: dict[str, Any] = {
        "dataset_id": HF_DATASET_ID,
        "default_city": DEFAULT_CITY,
        "row_count": row_count,
        "output_path": str(path),
        "budget_thresholds": {
            "low_max_inclusive": config.BUDGET_LOW_MAX,
            "medium_max_inclusive": config.BUDGET_MED_MAX,
            "rules": {
                "low": f"approx_cost <= {config.BUDGET_LOW_MAX}",
                "medium": (
                    f"{config.BUDGET_LOW_MAX} < approx_cost <= {config.BUDGET_MED_MAX}"
                ),
                "high": f"approx_cost > {config.BUDGET_MED_MAX}",
            },
        },
        "hf_column_map": HF_COLUMN_MAP,
        "columns": {
            "id": "stable hash id",
            "name": "restaurant name",
            "location": "locality / area from HF `location`",
            "city": "city (Bangalore for this dataset)",
            "cuisines": "list[str] cuisine tokens",
            "rating": "float 0-5 parsed from HF `rate`",
            "approx_cost": "float | null cost for two (INR)",
            "budget_band": "low | medium | high | null",
            "votes": "int vote count",
        },
    }
    SCHEMA_PATH.parent.mkdir(parents=True, exist_ok=True)
    SCHEMA_PATH.write_text(json.dumps(schema, indent=2), encoding="utf-8")


def save_processed(frame: pd.DataFrame, output_path: Path) -> Path:
    """Atomically write Parquet (temp file + replace)."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    tmp_path = output_path.with_suffix(output_path.suffix + ".tmp")
    try:
        frame.to_parquet(tmp_path, index=False)
        tmp_path.replace(output_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise

    write_schema(output_path, len(frame))
    return output_path


def run_ingest(output_path: Path | None = None, dataset_id: str = HF_DATASET_ID) -> Path:
    """Full ingest pipeline: load → clean → validate → save."""
    from zomato_rec.config import DATA_PATH

    target = output_path or DATA_PATH
    print(f"Loading dataset: {dataset_id}")
    raw = load_hf_dataframe(dataset_id)
    print(f"Raw rows: {len(raw):,}")

    # Optional raw snapshot (CSV sample only — full reviews are huge).
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    sample_raw_path = RAW_DIR / "hf_sample_head.csv"
    raw.head(100).drop(
        columns=[c for c in ("reviews_list", "menu_item") if c in raw.columns],
        errors="ignore",
    ).to_csv(sample_raw_path, index=False)
    print(f"Wrote raw sample: {sample_raw_path}")

    cleaned = clean_restaurants(raw)
    print(f"Processed rows: {len(cleaned):,}")

    validated = validate_sample_rows(cleaned, sample_size=min(50, len(cleaned)))
    print(f"Validated {validated} sample rows against Restaurant model")

    saved = save_processed(cleaned, target)
    print(f"Saved processed data: {saved}")
    print(f"Wrote schema: {SCHEMA_PATH}")

    print("\nSample restaurants:")
    sample_cols = ["id", "name", "location", "city", "cuisines", "rating", "approx_cost", "budget_band"]
    print(cleaned.loc[:, sample_cols].head(5).to_string(index=False))
    return saved
