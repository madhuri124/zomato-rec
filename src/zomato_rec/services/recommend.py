"""Recommendation orchestrator: filter → Groq LLM → parse → fallback."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import pandas as pd

from zomato_rec.config import LLM_MODEL, get_llm_api_key
from zomato_rec.data.filter import filter_restaurants
from zomato_rec.llm.client import LLMClient, LLMError, create_llm_client
from zomato_rec.llm.parser import ParseError, parse_llm_recommendations
from zomato_rec.llm.prompts import (
    PROMPT_VERSION,
    build_recommendation_messages,
    build_repair_prompt,
)
from zomato_rec.models import (
    PreferenceRequest,
    RankedRecommendation,
    RecommendationResponse,
    Restaurant,
)

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)


def _fallback_explanation(preferences: PreferenceRequest, relaxed: bool) -> str:
    parts = [
        f"Matched location '{preferences.location}'",
        f"budget={preferences.budget.value}",
        f"min_rating>={preferences.min_rating}",
    ]
    if preferences.cuisine:
        parts.append(f"cuisine~{preferences.cuisine}")
    text = "; ".join(parts) + "."
    if relaxed:
        text += " Some filters were relaxed to find matches."
    return text


def _fallback_response(
    preferences: PreferenceRequest,
    candidates: list[Restaurant],
    *,
    relaxed_filters: bool,
    relaxed_steps: list[str],
    reason: str | None,
    model: str | None,
) -> RecommendationResponse:
    top = candidates[: preferences.top_k]
    explanation = _fallback_explanation(preferences, relaxed_filters)
    recommendations = [
        RankedRecommendation(rank=index, restaurant=item, explanation=explanation)
        for index, item in enumerate(top, start=1)
    ]
    summary = None
    if recommendations:
        names = ", ".join(item.restaurant.name for item in recommendations[:3])
        summary = f"Top matches by rating/cost filters: {names}."
    return RecommendationResponse(
        preferences=preferences,
        relaxed_filters=relaxed_filters,
        relaxed_steps=relaxed_steps,
        summary=summary,
        source="fallback",
        recommendations=recommendations,
        reason=reason,
        prompt_version=PROMPT_VERSION,
        model=model,
    )


def _merge_llm_response(
    preferences: PreferenceRequest,
    candidates: list[Restaurant],
    *,
    relaxed_filters: bool,
    relaxed_steps: list[str],
    summary: str | None,
    ranked_ids: list[tuple[str, str]],
    model: str,
) -> RecommendationResponse:
    by_id = {item.id: item for item in candidates}
    recommendations: list[RankedRecommendation] = []
    for rank, (restaurant_id, explanation) in enumerate(ranked_ids, start=1):
        restaurant = by_id.get(restaurant_id)
        if restaurant is None:
            continue
        recommendations.append(
            RankedRecommendation(
                rank=rank,
                restaurant=restaurant,
                explanation=explanation,
            )
        )
    return RecommendationResponse(
        preferences=preferences,
        relaxed_filters=relaxed_filters,
        relaxed_steps=relaxed_steps,
        summary=summary,
        source="llm",
        recommendations=recommendations,
        reason=None,
        prompt_version=PROMPT_VERSION,
        model=model,
    )


def recommend(
    preferences: PreferenceRequest,
    *,
    frame: pd.DataFrame | None = None,
    llm_client: LLMClient | None = None,
    use_llm: bool = True,
) -> RecommendationResponse:
    """
    End-to-end recommend: structured filter, then Groq rank/explain.

    Falls back to filter ranking when the LLM is unavailable or returns bad JSON.
    """
    filter_result = filter_restaurants(preferences, frame)
    candidates = filter_result.candidates
    model_name = LLM_MODEL

    if not candidates:
        return RecommendationResponse(
            preferences=preferences,
            relaxed_filters=filter_result.relaxed_filters,
            relaxed_steps=filter_result.relaxed_steps,
            summary=None,
            source="fallback",
            recommendations=[],
            reason=filter_result.reason,
            prompt_version=PROMPT_VERSION,
            model=None,
        )

    if not use_llm:
        return _fallback_response(
            preferences,
            candidates,
            relaxed_filters=filter_result.relaxed_filters,
            relaxed_steps=filter_result.relaxed_steps,
            reason="LLM disabled (use_llm=False).",
            model=None,
        )

    client = llm_client
    if client is None:
        if get_llm_api_key() is None:
            logger.info("No Groq API key; using filter fallback")
            return _fallback_response(
                preferences,
                candidates,
                relaxed_filters=filter_result.relaxed_filters,
                relaxed_steps=filter_result.relaxed_steps,
                reason="Missing GROQ_API_KEY / LLM_API_KEY; used filter fallback.",
                model=None,
            )
        try:
            client = create_llm_client()
        except LLMError as exc:
            logger.warning("LLM client init failed: %s", exc)
            return _fallback_response(
                preferences,
                candidates,
                relaxed_filters=filter_result.relaxed_filters,
                relaxed_steps=filter_result.relaxed_steps,
                reason=str(exc),
                model=None,
            )

    model_name = getattr(client, "model", LLM_MODEL)
    allowed_ids = [item.id for item in candidates]
    system, user = build_recommendation_messages(preferences, candidates)

    raw: str | None = None
    try:
        raw = client.complete(system, user)
        parsed = parse_llm_recommendations(
            raw, allowed_ids=allowed_ids, top_k=preferences.top_k
        )
    except LLMError as provider_error:
        logger.warning("LLM provider failed (%s); using fallback", provider_error)
        return _fallback_response(
            preferences,
            candidates,
            relaxed_filters=filter_result.relaxed_filters,
            relaxed_steps=filter_result.relaxed_steps,
            reason=f"LLM failed ({provider_error}); used filter fallback.",
            model=model_name,
        )
    except ParseError as parse_error:
        logger.warning("LLM JSON invalid (%s); attempting repair", parse_error)
        try:
            assert raw is not None  # complete() succeeded if we are here
            repair_system, repair_user = build_repair_prompt(
                raw, allowed_ids=allowed_ids, top_k=preferences.top_k
            )
            repaired_raw = client.complete(repair_system, repair_user)
            parsed = parse_llm_recommendations(
                repaired_raw, allowed_ids=allowed_ids, top_k=preferences.top_k
            )
        except (LLMError, ParseError) as repair_error:
            logger.warning("LLM repair failed (%s); using fallback", repair_error)
            return _fallback_response(
                preferences,
                candidates,
                relaxed_filters=filter_result.relaxed_filters,
                relaxed_steps=filter_result.relaxed_steps,
                reason=f"LLM failed ({repair_error}); used filter fallback.",
                model=model_name,
            )

    ranked_ids = [
        (item.id, item.explanation) for item in parsed.recommendations if item.id
    ]
    if not ranked_ids:
        return _fallback_response(
            preferences,
            candidates,
            relaxed_filters=filter_result.relaxed_filters,
            relaxed_steps=filter_result.relaxed_steps,
            reason="LLM returned no usable ids; used filter fallback.",
            model=model_name,
        )

    response = _merge_llm_response(
        preferences,
        candidates,
        relaxed_filters=filter_result.relaxed_filters,
        relaxed_steps=filter_result.relaxed_steps,
        summary=parsed.summary,
        ranked_ids=ranked_ids,
        model=model_name,
    )
    logger.info(
        "recommend source=%s model=%s prompt_version=%s count=%s relaxed=%s",
        response.source,
        response.model,
        response.prompt_version,
        len(response.recommendations),
        response.relaxed_filters,
    )
    return response
