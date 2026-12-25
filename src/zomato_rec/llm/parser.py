"""Parse and validate LLM JSON recommendation payloads."""

from __future__ import annotations

import json
import re
from typing import Iterable

from zomato_rec.models import LLMRecommendationItem, LLMRecommendationPayload


class ParseError(ValueError):
    """Raised when LLM output cannot be turned into a valid payload."""


_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.IGNORECASE | re.DOTALL)


def extract_json_text(raw: str) -> str:
    """Strip markdown fences and isolate a JSON object if possible."""
    text = raw.strip()
    fence = _FENCE_RE.search(text)
    if fence:
        text = fence.group(1).strip()

    if text.startswith("{") and text.endswith("}"):
        return text

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def parse_llm_recommendations(
    raw: str,
    *,
    allowed_ids: Iterable[str],
    top_k: int,
) -> LLMRecommendationPayload:
    """
    Parse LLM text into a validated payload.

    - Drops recommendations whose id is not in allowed_ids
    - Dedupes by id (keeps first)
    - Truncates to top_k
    - Reassigns ranks 1..n by list order
    """
    allowed = set(allowed_ids)
    try:
        data = json.loads(extract_json_text(raw))
    except json.JSONDecodeError as exc:
        raise ParseError(f"Invalid JSON from LLM: {exc}") from exc

    try:
        payload = LLMRecommendationPayload.model_validate(data)
    except Exception as exc:  # noqa: BLE001 — pydantic ValidationError etc.
        raise ParseError(f"LLM JSON failed schema validation: {exc}") from exc

    cleaned: list[LLMRecommendationItem] = []
    seen: set[str] = set()
    for item in payload.recommendations:
        restaurant_id = str(item.id).strip()
        if restaurant_id not in allowed or restaurant_id in seen:
            continue
        seen.add(restaurant_id)
        explanation = (item.explanation or "").strip() or "Matched your preferences."
        cleaned.append(
            LLMRecommendationItem(
                id=restaurant_id,
                explanation=explanation,
            )
        )
        if len(cleaned) >= top_k:
            break

    if not cleaned:
        raise ParseError(
            "No valid restaurant ids remained after filtering hallucinations/duplicates"
        )

    ranked = [
        LLMRecommendationItem(id=item.id, rank=index, explanation=item.explanation)
        for index, item in enumerate(cleaned, start=1)
    ]
    summary = payload.summary.strip() if payload.summary else None
    return LLMRecommendationPayload(summary=summary, recommendations=ranked)
