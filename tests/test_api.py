"""FastAPI contract tests (offline fixtures + mocked LLM)."""

from __future__ import annotations

from fastapi.testclient import TestClient

import zomato_rec.app.api as api_module
from zomato_rec.app.api import app
from zomato_rec.config import DATA_PATH
from zomato_rec.data.filter import filter_restaurants
from zomato_rec.llm.client import LLMClient
from zomato_rec.models import PreferenceRequest
from zomato_rec.services.recommend import recommend as real_recommend


class OkClient(LLMClient):
    model = "api-mock-model"

    def __init__(self, restaurant_id: str) -> None:
        self._id = restaurant_id

    def complete(self, system: str, user: str) -> str:
        return (
            '{"summary": "API summary", "recommendations": ['
            f'{{"id": "{self._id}", "rank": 1, "explanation": "API pick"}}'
            "]}"
        )


client = TestClient(app)


def test_home_page_renders_concierge_ui() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "Zomato Rec" in response.text
    assert "Find restaurants that fit tonight" in response.text
    assert "Find restaurants" in response.text
    assert "/static/styles.css" in response.text
    assert "/static/images/food-6.jpg" in response.text
    assert "North Indian" in response.text


def test_home_form_requires_location() -> None:
    response = client.post(
        "/",
        data={
            "location": "   ",
            "budget": "medium",
            "cuisine": "Italian",
            "min_rating": "4.0",
            "top_k": "5",
        },
    )
    assert response.status_code == 200
    assert "Please enter a location." in response.text


def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code in (200, 503)
    body = response.json()
    assert "status" in body
    assert "data_file_present" in body
    assert "ui_assets_present" in body
    if DATA_PATH.exists():
        assert response.status_code == 200
        assert body["status"] == "ok"
        assert body["ui_assets_present"] is True


def test_static_ui_assets_are_served() -> None:
    for path in (
        "/static/styles.css",
        "/static/app.js",
        "/static/vendor/gsap.min.js",
        "/static/images/food-2.png",
    ):
        response = client.get(path)
        assert response.status_code == 200, path
        assert response.content


def test_meta_endpoint() -> None:
    if not DATA_PATH.exists():
        response = client.get("/meta")
        assert response.status_code == 503
        return
    response = client.get("/meta")
    assert response.status_code == 200
    body = response.json()
    assert body["restaurant_count"] > 0
    assert "locations" in body
    assert "cuisines" in body


def test_recommend_validation_error() -> None:
    response = client.post("/recommend", json={"location": "   ", "budget": "medium"})
    assert response.status_code == 422


def test_recommend_endpoint_with_mock(monkeypatch, fixture_frame) -> None:
    prefs = PreferenceRequest(
        location="Indiranagar",
        budget="medium",
        cuisine="Italian",
        min_rating=4.0,
        top_k=2,
    )
    fr = filter_restaurants(prefs, fixture_frame, relax=False)
    assert fr.candidates
    cid = fr.candidates[0].id

    def _fake_recommend(preferences, **kwargs):
        return real_recommend(
            preferences,
            frame=fixture_frame,
            llm_client=OkClient(cid),
        )

    monkeypatch.setattr(api_module, "recommend", _fake_recommend)

    response = client.post(
        "/recommend",
        json={
            "location": "Indiranagar",
            "budget": "medium",
            "cuisine": "Italian",
            "min_rating": 4.0,
            "top_k": 2,
            "additional_preferences": "quiet",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "llm"
    assert body["summary"] == "API summary"
    assert body["recommendations"]
    assert body["recommendations"][0]["restaurant"]["id"] == cid
