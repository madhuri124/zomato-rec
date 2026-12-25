"""Shared Pydantic models for restaurant data and preferences."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from zomato_rec.config import DEFAULT_TOP_K, MAX_ADDITIONAL_PREFS_LEN


class BudgetBand(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Restaurant(BaseModel):
    """Internal restaurant record produced by ingestion."""

    id: str
    name: str
    location: str
    city: str | None = None
    cuisines: list[str] = Field(default_factory=list)
    rating: float
    approx_cost: float | None = None
    budget_band: Literal["low", "medium", "high"] | None = None
    votes: int | None = None

    @field_validator("name", "location")
    @classmethod
    def strip_nonempty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("must be a non-empty string")
        return cleaned

    @field_validator("cuisines", mode="before")
    @classmethod
    def normalize_cuisines(cls, value: object) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            return [value] if value.strip() else []
        if isinstance(value, (list, tuple, set)):
            return [str(item).strip() for item in value if str(item).strip()]
        if hasattr(value, "tolist"):
            try:
                as_list = value.tolist()
            except (TypeError, AttributeError, ValueError):
                return []
            if isinstance(as_list, list):
                return [str(item).strip() for item in as_list if str(item).strip()]
            if as_list is None:
                return []
            text = str(as_list).strip()
            return [text] if text else []
        return []


class PreferenceRequest(BaseModel):
    """Validated user preferences for filtering (and later LLM ranking)."""

    location: str = Field(min_length=1)
    budget: BudgetBand = BudgetBand.MEDIUM
    cuisine: str = ""
    min_rating: float = Field(default=3.5, ge=0, le=5)
    additional_preferences: str = ""
    top_k: int = Field(default=DEFAULT_TOP_K, ge=1, le=50)

    @field_validator("location")
    @classmethod
    def location_nonempty(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("location must be a non-empty string")
        return cleaned

    @field_validator("cuisine", mode="before")
    @classmethod
    def cuisine_optional(cls, value: object) -> str:
        # Empty cuisine = any cuisine (documented policy).
        if value is None:
            return ""
        return " ".join(str(value).split())

    @field_validator("additional_preferences", mode="before")
    @classmethod
    def truncate_additional_prefs(cls, value: object) -> str:
        if value is None:
            return ""
        text = str(value).replace("\x00", "")
        # Strip most control chars but keep newlines/tabs as spaces.
        text = "".join(
            ch if (ch == "\n" or ch == "\t" or ord(ch) >= 32) else " " for ch in text
        )
        text = " ".join(text.split())
        if len(text) > MAX_ADDITIONAL_PREFS_LEN:
            text = text[:MAX_ADDITIONAL_PREFS_LEN]
        return text

    @field_validator("budget", mode="before")
    @classmethod
    def normalize_budget(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value


class FilterResult(BaseModel):
    """Outcome of the structured restaurant filter (Phase 1)."""

    preferences: PreferenceRequest
    candidates: list[Restaurant] = Field(default_factory=list)
    relaxed_filters: bool = False
    relaxed_steps: list[str] = Field(default_factory=list)
    reason: str | None = None


class RankedRecommendation(BaseModel):
    rank: int
    restaurant: Restaurant
    explanation: str = ""


class LLMRecommendationItem(BaseModel):
    """Compact item expected from the LLM JSON payload (before merge)."""

    id: str
    rank: int | None = None
    explanation: str = ""


class LLMRecommendationPayload(BaseModel):
    """Schema the LLM is asked to return."""

    summary: str | None = None
    recommendations: list[LLMRecommendationItem] = Field(default_factory=list)


class RecommendationResponse(BaseModel):
    preferences: PreferenceRequest
    relaxed_filters: bool = False
    relaxed_steps: list[str] = Field(default_factory=list)
    summary: str | None = None
    source: Literal["llm", "fallback"] = "fallback"
    recommendations: list[RankedRecommendation] = Field(default_factory=list)
    reason: str | None = None
    prompt_version: str | None = None
    model: str | None = None
