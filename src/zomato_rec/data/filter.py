"""
Structured restaurant filter (Phase 1).

Hard constraints (when applied):
1. Location match (case-insensitive; city aliases; contains on location/city)
2. Cuisine token match (case-insensitive; substring on cuisine tokens allowed)
3. rating >= min_rating
4. budget_band equals requested band (null bands excluded)

Sort: rating desc, approx_cost asc (nulls last), id asc (stable ties).
Cap: CANDIDATE_LIMIT.

Relax order when zero matches (cumulative):
1. drop_cuisine
2. widen_budget  (include adjacent bands)
3. drop_budget
4. lower_rating  (min_rating -= 1.0, floor at 0)

`additional_preferences` is intentionally ignored here (LLM-only in Phase 2).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

import pandas as pd

from zomato_rec.config import (
    CANDIDATE_LIMIT,
    LOCATION_ALIASES,
    MIN_LOCATION_QUERY_LEN,
)
from zomato_rec.data.loader import load_restaurants
from zomato_rec.models import FilterResult, PreferenceRequest, Restaurant

# Adjacent bands for widen_budget step.
_BUDGET_WIDEN: dict[str, set[str]] = {
    "low": {"low", "medium"},
    "medium": {"low", "medium", "high"},
    "high": {"medium", "high"},
}

RELAX_ORDER = ("drop_cuisine", "widen_budget", "drop_budget", "lower_rating")


@dataclass(frozen=True)
class _FilterFlags:
    use_cuisine: bool = True
    budget_mode: str = "exact"  # exact | widen | off
    rating_floor: float | None = None  # None → use preferences.min_rating


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())


def _location_needles(query: str) -> list[str]:
    """Build match needles including aliases (e.g. Bangalore ↔ Bengaluru)."""
    cleaned = _normalize_ws(query)
    folded = cleaned.casefold()
    needles = {folded}
    if folded in LOCATION_ALIASES:
        needles.update(LOCATION_ALIASES[folded])
    return sorted(needles)


def _location_match_mask(frame: pd.DataFrame, query: str) -> pd.Series:
    needles = _location_needles(query)
    short_query = len(_normalize_ws(query)) < MIN_LOCATION_QUERY_LEN

    loc = frame["location"].fillna("").astype(str).map(lambda v: v.casefold())
    city = frame["city"].fillna("").astype(str).map(lambda v: v.casefold())
    combined = loc + " " + city

    mask = pd.Series(False, index=frame.index)
    for needle in needles:
        if not needle:
            continue
        if short_query:
            # Avoid "Del" false positives: require token equality / word boundary.
            pattern = rf"(?:^|[^\w]){re.escape(needle)}(?:$|[^\w])"
            mask = mask | combined.str.contains(pattern, regex=True, na=False)
        else:
            mask = mask | loc.str.contains(needle, regex=False, na=False)
            mask = mask | city.str.contains(needle, regex=False, na=False)
    return mask


def _cuisine_match_mask(frame: pd.DataFrame, cuisine: str) -> pd.Series:
    """
    Match if any cuisine token equals the query (casefold) OR contains it.

    Example: query "Indian" matches token "North Indian" (substring policy).
    """
    needle = _normalize_ws(cuisine).casefold()
    if not needle:
        return pd.Series(True, index=frame.index)

    def row_matches(value: object) -> bool:
        # Parquet/pandas often yields numpy arrays, not plain lists.
        if value is None:
            tokens: list[str] = []
        elif isinstance(value, str):
            tokens = [value.casefold()] if value.strip() else []
        elif isinstance(value, (list, tuple, set)):
            tokens = [str(item).casefold() for item in value]
        elif hasattr(value, "tolist"):
            try:
                as_list = value.tolist()
            except (TypeError, AttributeError, ValueError):
                as_list = None
            if isinstance(as_list, list):
                tokens = [str(item).casefold() for item in as_list]
            elif as_list is None:
                tokens = []
            else:
                tokens = [str(as_list).casefold()]
        else:
            tokens = [str(value).casefold()]
        for token in tokens:
            if not token or token == "nan":
                continue
            if needle == token or needle in token:
                return True
        return False

    return frame["cuisines"].map(row_matches)


def _budget_mask(frame: pd.DataFrame, budget: str, mode: str) -> pd.Series:
    bands = frame["budget_band"]
    known = bands.notna()
    if mode == "off":
        return pd.Series(True, index=frame.index)
    if mode == "widen":
        allowed = _BUDGET_WIDEN.get(budget, {budget})
        return known & bands.isin(allowed)
    # exact
    return known & (bands == budget)


def _rating_mask(frame: pd.DataFrame, min_rating: float) -> pd.Series:
    ratings = pd.to_numeric(frame["rating"], errors="coerce")
    return ratings.notna() & (ratings >= min_rating)


def _apply_filters(
    frame: pd.DataFrame,
    preferences: PreferenceRequest,
    flags: _FilterFlags,
) -> pd.DataFrame:
    # additional_preferences is deliberately unused.
    mask = _location_match_mask(frame, preferences.location)

    if flags.use_cuisine and preferences.cuisine.strip():
        mask = mask & _cuisine_match_mask(frame, preferences.cuisine)

    rating_floor = (
        preferences.min_rating if flags.rating_floor is None else flags.rating_floor
    )
    mask = mask & _rating_mask(frame, rating_floor)
    mask = mask & _budget_mask(frame, preferences.budget.value, flags.budget_mode)
    return frame.loc[mask].copy()


def _sort_and_cap(frame: pd.DataFrame, limit: int = CANDIDATE_LIMIT) -> pd.DataFrame:
    if frame.empty:
        return frame
    working = frame.copy()
    working["_cost_sort"] = pd.to_numeric(working["approx_cost"], errors="coerce")
    working = working.sort_values(
        by=["rating", "_cost_sort", "id"],
        ascending=[False, True, True],
        na_position="last",
        kind="mergesort",
    )
    working = working.drop(columns=["_cost_sort"])
    return working.head(limit).reset_index(drop=True)


def _rows_to_restaurants(frame: pd.DataFrame) -> list[Restaurant]:
    restaurants: list[Restaurant] = []
    for record in frame.to_dict(orient="records"):
        # Parquet may yield float nan for optional numerics.
        if record.get("approx_cost") is not None and isinstance(
            record["approx_cost"], float
        ):
            if math.isnan(record["approx_cost"]):
                record["approx_cost"] = None
        if record.get("budget_band") is not None and (
            isinstance(record["budget_band"], float)
            and math.isnan(record["budget_band"])
        ):
            record["budget_band"] = None
        restaurants.append(Restaurant.model_validate(record))
    return restaurants


def _flags_for_steps(steps: list[str], preferences: PreferenceRequest) -> _FilterFlags:
    use_cuisine = "drop_cuisine" not in steps
    if "drop_budget" in steps:
        budget_mode = "off"
    elif "widen_budget" in steps:
        budget_mode = "widen"
    else:
        budget_mode = "exact"

    rating_floor: float | None = None
    if "lower_rating" in steps:
        rating_floor = max(0.0, preferences.min_rating - 1.0)

    return _FilterFlags(
        use_cuisine=use_cuisine,
        budget_mode=budget_mode,
        rating_floor=rating_floor,
    )


def filter_restaurants(
    preferences: PreferenceRequest,
    frame: pd.DataFrame | None = None,
    *,
    candidate_limit: int = CANDIDATE_LIMIT,
    relax: bool = True,
) -> FilterResult:
    """
    Filter restaurants by preferences; optionally relax constraints if empty.

    Returns at most `candidate_limit` restaurants. Never uses additional_preferences.
    """
    data = frame if frame is not None else load_restaurants()

    applied_steps: list[str] = []
    matched = _apply_filters(data, preferences, _flags_for_steps(applied_steps, preferences))

    if matched.empty and relax:
        for step in RELAX_ORDER:
            applied_steps.append(step)
            matched = _apply_filters(
                data, preferences, _flags_for_steps(applied_steps, preferences)
            )
            if not matched.empty:
                break

    capped = _sort_and_cap(matched, limit=candidate_limit)
    candidates = _rows_to_restaurants(capped)

    if not candidates:
        return FilterResult(
            preferences=preferences,
            candidates=[],
            relaxed_filters=bool(applied_steps),
            relaxed_steps=applied_steps,
            reason=(
                "No restaurants matched your location"
                + (" even after relaxing filters" if applied_steps else "")
                + ". Try a broader area (e.g. Bangalore) or a different cuisine/budget."
            ),
        )

    return FilterResult(
        preferences=preferences,
        candidates=candidates,
        relaxed_filters=bool(applied_steps),
        relaxed_steps=applied_steps,
        reason=None,
    )
