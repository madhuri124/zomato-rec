"""Orchestrator tests with mocked LLM clients (offline)."""

from __future__ import annotations

import importlib

from zomato_rec.data.filter import filter_restaurants
from zomato_rec.llm.client import LLMClient, LLMError
from zomato_rec.llm.prompts import PROMPT_VERSION
from zomato_rec.models import PreferenceRequest
from zomato_rec.services.recommend import recommend


class OkClient(LLMClient):
    model = "mock-model"

    def __init__(self, restaurant_id: str) -> None:
        self._id = restaurant_id

    def complete(self, system: str, user: str) -> str:
        return (
            '{"summary": "Mock summary", "recommendations": ['
            f'{{"id": "{self._id}", "rank": 1, "explanation": "Because Italian"}}'
            "]}"
        )


class BadJsonClient(LLMClient):
    model = "bad-json-model"

    def complete(self, system: str, user: str) -> str:
        if "Fix the following" in user or "repair" in system.lower():
            return '{"recommendations": [{"id": "still-bad", "explanation": "x"}]}'
        return "not json at all {{{"


class BoomClient(LLMClient):
    model = "boom-model"

    def complete(self, system: str, user: str) -> str:
        raise LLMError("provider down")


def _prefs() -> PreferenceRequest:
    return PreferenceRequest(
        location="Indiranagar",
        budget="medium",
        cuisine="Italian",
        min_rating=4.0,
        additional_preferences="family-friendly",
        top_k=2,
    )


def test_recommend_llm_success(fixture_frame) -> None:
    prefs = _prefs()
    fr = filter_restaurants(prefs, fixture_frame, relax=False)
    assert fr.candidates
    cid = fr.candidates[0].id

    result = recommend(prefs, frame=fixture_frame, llm_client=OkClient(cid))
    assert result.source == "llm"
    assert result.model == "mock-model"
    assert result.prompt_version == PROMPT_VERSION
    assert result.summary == "Mock summary"
    assert result.recommendations[0].restaurant.id == cid
    assert "Italian" in result.recommendations[0].explanation or result.recommendations[
        0
    ].explanation


def test_recommend_provider_failure_fallback(fixture_frame) -> None:
    prefs = _prefs()
    result = recommend(prefs, frame=fixture_frame, llm_client=BoomClient())
    assert result.source == "fallback"
    assert len(result.recommendations) > 0
    assert result.prompt_version == PROMPT_VERSION
    assert result.reason is not None


def test_recommend_bad_json_then_fallback(fixture_frame) -> None:
    prefs = _prefs()
    result = recommend(prefs, frame=fixture_frame, llm_client=BadJsonClient())
    assert result.source == "fallback"
    assert len(result.recommendations) > 0


def test_recommend_missing_key_fallback(monkeypatch, fixture_frame) -> None:
    recommend_module = importlib.import_module("zomato_rec.services.recommend")
    monkeypatch.setattr(recommend_module, "get_llm_api_key", lambda: None)
    result = recommend(_prefs(), frame=fixture_frame)
    assert result.source == "fallback"
    assert len(result.recommendations) > 0
    assert "GROQ_API_KEY" in (result.reason or "")


def test_recommend_use_llm_false(fixture_frame) -> None:
    prefs = _prefs()
    result = recommend(prefs, frame=fixture_frame, use_llm=False)
    assert result.source == "fallback"
    assert "disabled" in (result.reason or "").lower()
    assert len(result.recommendations) <= prefs.top_k


def test_recommend_empty_location_result(fixture_frame) -> None:
    prefs = PreferenceRequest(
        location="UnknownCityXYZ",
        budget="high",
        cuisine="Martian",
        min_rating=4.9,
        top_k=3,
    )
    result = recommend(prefs, frame=fixture_frame, use_llm=False)
    assert result.recommendations == []
    assert result.source == "fallback"
    assert result.reason is not None
