"""Versioned prompt templates for Groq recommendation ranking."""

from __future__ import annotations

import json
from typing import Any

from zomato_rec.models import PreferenceRequest, Restaurant

PROMPT_VERSION = "v1"

SYSTEM_PROMPT = """You are a restaurant recommendation assistant for a Zomato-like dataset.
Rules:
- Use ONLY restaurants from the provided candidate list.
- Do NOT invent restaurants, ids, ratings, or costs.
- Hard filters may already be applied; use additional_preferences for soft ranking only.
- Return valid JSON only (no markdown fences, no commentary).
- Every recommendation id MUST be copied exactly from the candidate list.
"""


def _compact_restaurant(restaurant: Restaurant) -> dict[str, Any]:
    return {
        "id": restaurant.id,
        "name": restaurant.name,
        "location": restaurant.location,
        "cuisines": restaurant.cuisines,
        "rating": restaurant.rating,
        "approx_cost": restaurant.approx_cost,
    }


def build_recommendation_messages(
    preferences: PreferenceRequest,
    candidates: list[Restaurant],
) -> tuple[str, str]:
    """Return (system, user) prompts for ranking/explanation."""
    prefs_payload = {
        "location": preferences.location,
        "budget": preferences.budget.value,
        "cuisine": preferences.cuisine or None,
        "min_rating": preferences.min_rating,
        "additional_preferences": preferences.additional_preferences or None,
        "top_k": preferences.top_k,
    }
    candidates_payload = [_compact_restaurant(item) for item in candidates]

    user_prompt = f"""User preferences:
{json.dumps(prefs_payload, ensure_ascii=False, indent=2)}

Candidate restaurants:
{json.dumps(candidates_payload, ensure_ascii=False, indent=2)}

Return JSON with this exact shape:
{{
  "summary": "short overview of the recommendations",
  "recommendations": [
    {{
      "id": "<candidate id>",
      "rank": 1,
      "explanation": "1-2 sentences why this fits the user"
    }}
  ]
}}

Rules:
- Return at most {preferences.top_k} recommendations
- Every id must come from the candidate list
- Prefer higher rating when preferences are equally met
- Prefer cost closer to the user's budget band when tied
- Prefer candidates that better match additional_preferences when present
- Rank must start at 1 and increase by 1
"""
    return SYSTEM_PROMPT, user_prompt


def build_repair_prompt(raw_text: str, allowed_ids: list[str], top_k: int) -> tuple[str, str]:
    """Ask the model to fix invalid JSON into the required schema."""
    system = (
        "You repair malformed recommendation JSON. "
        "Return valid JSON only, no markdown. "
        "Only use ids from the allowed list."
    )
    user = f"""Fix the following into valid JSON with keys summary and recommendations
(recommendations items: id, rank, explanation). At most {top_k} items.
Allowed ids: {json.dumps(allowed_ids)}

Broken output:
{raw_text}
"""
    return system, user
