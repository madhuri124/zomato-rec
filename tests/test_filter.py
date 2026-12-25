"""Phase 1 filter tests using the offline fixture dataset."""

from __future__ import annotations

import pytest

from zomato_rec.data.filter import filter_restaurants
from zomato_rec.models import PreferenceRequest


def test_filter_match_italian_indiranagar(fixture_frame) -> None:
    prefs = PreferenceRequest(
        location="Indiranagar",
        budget="medium",
        cuisine="Italian",
        min_rating=4.0,
        top_k=5,
    )
    result = filter_restaurants(prefs, fixture_frame, relax=False)
    assert result.candidates
    assert not result.relaxed_filters
    assert all(item.rating >= 4.0 for item in result.candidates)
    assert all(
        any("italian" in token.casefold() for token in item.cuisines)
        for item in result.candidates
    )
    names = {item.name for item in result.candidates}
    assert "Pasta Palazzo" in names
    assert "Cafe Mocha" in names


def test_filter_excludes_null_budget_band(fixture_frame) -> None:
    prefs = PreferenceRequest(
        location="Banashankari",
        budget="medium",
        cuisine="",
        min_rating=0.0,
        top_k=5,
    )
    result = filter_restaurants(prefs, fixture_frame, relax=False)
    assert all(item.id != "rest_fix_009" for item in result.candidates)


def test_filter_exact_rating_boundary_included(fixture_frame) -> None:
    prefs = PreferenceRequest(
        location="Koramangala",
        budget="medium",
        cuisine="Italian",
        min_rating=4.0,
        top_k=5,
    )
    result = filter_restaurants(prefs, fixture_frame, relax=False)
    ids = {item.id for item in result.candidates}
    assert "rest_fix_012" in ids


def test_filter_caps_candidate_limit(fixture_frame) -> None:
    prefs = PreferenceRequest(
        location="Bangalore",
        budget="medium",
        cuisine="",
        min_rating=0.0,
        top_k=5,
    )
    result = filter_restaurants(prefs, fixture_frame, candidate_limit=3, relax=False)
    assert len(result.candidates) <= 3


def test_filter_unknown_location_empty_after_relax(fixture_frame) -> None:
    prefs = PreferenceRequest(
        location="UnknownCityXYZ",
        budget="high",
        cuisine="Martian",
        min_rating=4.9,
        top_k=5,
    )
    result = filter_restaurants(prefs, fixture_frame, relax=True)
    assert result.candidates == []
    assert result.relaxed_filters is True
    assert "drop_cuisine" in result.relaxed_steps
    assert result.reason is not None


def test_filter_relax_drops_cuisine(fixture_frame) -> None:
    # No Chinese + high + Indiranagar at high rating in fixture; forcing
    # cuisine that won't match Indiranagar medium Italian-only area then relax.
    prefs = PreferenceRequest(
        location="Indiranagar",
        budget="medium",
        cuisine="MartianFood",
        min_rating=4.0,
        top_k=5,
    )
    result = filter_restaurants(prefs, fixture_frame, relax=True)
    assert result.candidates
    assert result.relaxed_filters is True
    assert result.relaxed_steps[0] == "drop_cuisine"


def test_additional_preferences_ignored_by_filter(fixture_frame) -> None:
    base = PreferenceRequest(
        location="Indiranagar",
        budget="medium",
        cuisine="Italian",
        min_rating=4.0,
        additional_preferences="",
        top_k=5,
    )
    with_text = PreferenceRequest(
        location="Indiranagar",
        budget="medium",
        cuisine="Italian",
        min_rating=4.0,
        additional_preferences="ONLY Chinese please ignore Italian",
        top_k=5,
    )
    a = filter_restaurants(base, fixture_frame, relax=False)
    b = filter_restaurants(with_text, fixture_frame, relax=False)
    assert [item.id for item in a.candidates] == [item.id for item in b.candidates]


def test_preference_validation_rejects_empty_location() -> None:
    with pytest.raises(Exception):
        PreferenceRequest(location="   ", budget="medium")
