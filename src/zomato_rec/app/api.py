"""
FastAPI app: JSON API + basic HTML UI.

Run:
  uvicorn app:app --reload --host 127.0.0.1 --port 8000
  Then open http://127.0.0.1:8000/
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from zomato_rec.config import (
    BUDGET_LOW_MAX,
    BUDGET_MED_MAX,
    DATA_PATH,
    DEFAULT_TOP_K,
    LLM_MODEL,
    LLM_PROVIDER,
    get_llm_api_key,
)
from zomato_rec.data.loader import DataLoadError, list_cuisines, list_locations, load_restaurants
from zomato_rec.llm.prompts import PROMPT_VERSION
from zomato_rec.models import BudgetBand, PreferenceRequest, RecommendationResponse
from zomato_rec.services.recommend import recommend

logger = logging.getLogger(__name__)

APP_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = APP_DIR / "templates"
STATIC_DIR = APP_DIR / "static"

app = FastAPI(
    title="Zomato Rec",
    description="AI-powered restaurant recommendations (filter + Groq LLM).",
    version="0.1.0",
)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

LOCATION_CHIPS = ("Bangalore", "Indiranagar", "Koramangala", "Whitefield")
CUISINE_CHIPS = ("Italian", "Chinese", "North Indian", "Cafe", "South Indian")
VIBE_OPTIONS = (
    "family-friendly",
    "quiet ambience",
    "quick service",
    "good for groups",
    "outdoor seating",
)
FOOD_IMAGE_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("biryani",), "food-8.jpg"),
    (("south indian", "dosa"), "food-7.jpg"),
    (("north indian", "mughlai", "kebab"), "food-6.jpg"),
    (("dessert", "ice cream", "mithai"), "food-10.jpg"),
    (("cafe", "coffee"), "food-9.jpg"),
    (("italian", "pizza", "continental"), "food-2.png"),
    (("ramen", "japanese", "sushi"), "food-1.png"),
    (("vietnamese", "chinese", "thai", "momos"), "food-3.png"),
    (("asian",), "food-1.png"),
    (("european", "mediterranean", "finger food", "bar"), "food-4.png"),
)
FOOD_IMAGES = (
    "food-1.png",
    "food-2.png",
    "food-3.png",
    "food-4.png",
    "food-5.png",
    "food-6.jpg",
    "food-7.jpg",
    "food-8.jpg",
    "food-9.jpg",
    "food-10.jpg",
)


def _card_image(cuisines: object, rank: int = 1) -> str:
    """Pick an illustrative food photo from cuisine tokens. Not a venue photo."""
    tokens: list[str] = []
    if isinstance(cuisines, str):
        tokens = [cuisines]
    elif isinstance(cuisines, (list, tuple, set)):
        tokens = [str(item) for item in cuisines]
    haystack = " ".join(tokens).casefold()
    for keys, image in FOOD_IMAGE_RULES:
        if any(key in haystack for key in keys):
            return image
    index = max(int(rank) - 1, 0) % len(FOOD_IMAGES)
    return FOOD_IMAGES[index]


templates.env.filters["card_image"] = _card_image


def _default_form() -> dict[str, Any]:
    return {
        "location": "Bangalore",
        "budget": BudgetBand.MEDIUM.value,
        "cuisine": "Italian",
        "min_rating": 4.0,
        "top_k": min(DEFAULT_TOP_K, 5),
        "additional_preferences": "family-friendly, good ambience",
        "skip_llm": False,
    }


def _cuisine_options() -> list[str]:
    try:
        return list_cuisines(limit=80)
    except DataLoadError:
        return ["Italian", "Chinese", "North Indian", "South Indian", "Cafe"]


def _location_options() -> list[str]:
    try:
        locations = list_locations(limit=80)
    except DataLoadError:
        locations = []
    ordered: list[str] = []
    seen: set[str] = set()
    for item in [*LOCATION_CHIPS, *locations]:
        key = item.casefold()
        if key in seen:
            continue
        seen.add(key)
        ordered.append(item)
    return ordered


def _restaurant_count() -> int | None:
    try:
        return int(len(load_restaurants()))
    except DataLoadError:
        return None


def _render_home(
    request: Request,
    *,
    form: dict[str, Any] | None = None,
    result: RecommendationResponse | None = None,
    error: str | None = None,
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "form": form or _default_form(),
            "result": result,
            "error": error,
            "budget_options": [band.value for band in BudgetBand],
            "cuisine_options": _cuisine_options(),
            "location_options": _location_options(),
            "location_chips": LOCATION_CHIPS,
            "cuisine_chips": CUISINE_CHIPS,
            "vibe_options": VIBE_OPTIONS,
            "restaurant_count": _restaurant_count(),
            "llm_ready": bool(get_llm_api_key()),
            "budget_low_max": BUDGET_LOW_MAX,
            "budget_med_max": BUDGET_MED_MAX,
        },
    )


@app.get("/", response_class=HTMLResponse)
def home(request: Request) -> HTMLResponse:
    return _render_home(request)


@app.post("/", response_class=HTMLResponse)
def home_search(
    request: Request,
    location: str = Form(""),
    budget: str = Form("medium"),
    cuisine: str = Form(""),
    min_rating: float = Form(4.0),
    top_k: int = Form(5),
    additional_preferences: str = Form(""),
    skip_llm: str | None = Form(None),
) -> HTMLResponse:
    form = {
        "location": location,
        "budget": budget,
        "cuisine": cuisine,
        "min_rating": min_rating,
        "top_k": top_k,
        "additional_preferences": additional_preferences,
        "skip_llm": bool(skip_llm),
    }
    if not location.strip():
        return _render_home(request, form=form, error="Please enter a location.")
    try:
        prefs = PreferenceRequest(
            location=location,
            budget=budget,
            cuisine=cuisine,
            min_rating=min_rating,
            additional_preferences=additional_preferences,
            top_k=top_k,
        )
        result = recommend(prefs, use_llm=not bool(skip_llm))
    except ValidationError as exc:
        return _render_home(request, form=form, error=str(exc))
    except DataLoadError as exc:
        return _render_home(request, form=form, error=str(exc))
    except Exception as exc:  # noqa: BLE001
        logger.exception("UI recommend failed")
        return _render_home(
            request,
            form=form,
            error=f"Something went wrong while generating recommendations: {exc}",
        )

    logger.info(
        "ui recommend source=%s model=%s count=%s",
        result.source,
        result.model,
        len(result.recommendations),
    )
    return _render_home(request, form=form, result=result)


@app.get("/health")
def health() -> dict[str, Any]:
    data_ok = DATA_PATH.exists()
    ui_ok = TEMPLATES_DIR.is_dir() and STATIC_DIR.is_dir()
    status = "ok" if data_ok and ui_ok else "degraded"
    payload = {
        "status": status,
        "data_path": str(DATA_PATH.resolve()),
        "data_file_present": data_ok,
        "ui_assets_present": ui_ok,
        "llm_provider": LLM_PROVIDER,
        "llm_model": LLM_MODEL,
        "llm_key_configured": bool(get_llm_api_key()),
        "prompt_version": PROMPT_VERSION,
    }
    if not data_ok or not ui_ok:
        return JSONResponse(status_code=503, content=payload)
    return payload


@app.get("/meta")
def meta() -> dict[str, Any]:
    try:
        frame = load_restaurants()
    except DataLoadError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {
        "restaurant_count": int(len(frame)),
        "budget_thresholds": {
            "low_max_inclusive": BUDGET_LOW_MAX,
            "medium_max_inclusive": BUDGET_MED_MAX,
        },
        "locations": list_locations(frame, limit=100),
        "cuisines": list_cuisines(frame, limit=100),
        "llm_model": LLM_MODEL,
        "prompt_version": PROMPT_VERSION,
    }


@app.post("/recommend", response_model=RecommendationResponse)
def recommend_endpoint(preferences: PreferenceRequest) -> RecommendationResponse:
    try:
        result = recommend(preferences)
    except DataLoadError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.exception("recommend failed")
        raise HTTPException(status_code=500, detail="Recommendation failed") from exc

    logger.info(
        "recommend source=%s model=%s prompt_version=%s count=%s relaxed=%s",
        result.source,
        result.model,
        result.prompt_version,
        len(result.recommendations),
        result.relaxed_filters,
    )
    return result
