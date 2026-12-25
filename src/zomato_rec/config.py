"""Central configuration for paths, budget thresholds, and dataset settings."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# Project root: .../Zomato_1stproject
PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"

DEFAULT_DATA_PATH = PROCESSED_DIR / "restaurants.parquet"
SCHEMA_PATH = PROCESSED_DIR / "schema.json"

DATA_PATH = Path(os.getenv("DATA_PATH", str(DEFAULT_DATA_PATH)))

HF_DATASET_ID = os.getenv(
    "HF_DATASET_ID",
    "ManikaSaini/zomato-restaurant-recommendation",
)

# Inclusive upper bounds:
#   low:    approx_cost <= BUDGET_LOW_MAX
#   medium: BUDGET_LOW_MAX < approx_cost <= BUDGET_MED_MAX
#   high:   approx_cost > BUDGET_MED_MAX
BUDGET_LOW_MAX = float(os.getenv("BUDGET_LOW_MAX", "500"))
BUDGET_MED_MAX = float(os.getenv("BUDGET_MED_MAX", "1000"))

# This HF dataset is Bangalore-centric; used when city is not in source rows.
DEFAULT_CITY = "Bangalore"

# Field length caps (edge-case hygiene)
MAX_NAME_LEN = 200
MAX_LOCATION_LEN = 200
MAX_CUISINE_TOKEN_LEN = 60
MAX_ADDITIONAL_PREFS_LEN = int(os.getenv("MAX_ADDITIONAL_PREFS_LEN", "500"))
MIN_LOCATION_QUERY_LEN = 3

# Filter / recommendation knobs
CANDIDATE_LIMIT = int(os.getenv("CANDIDATE_LIMIT", "25"))
DEFAULT_TOP_K = int(os.getenv("DEFAULT_TOP_K", "5"))

# Location aliases (query casefold → canonical tokens to also match)
LOCATION_ALIASES: dict[str, tuple[str, ...]] = {
    "bengaluru": ("bangalore", "bengaluru"),
    "bangalore": ("bangalore", "bengaluru"),
}

REQUIRED_RESTAURANT_COLUMNS = (
    "id",
    "name",
    "location",
    "city",
    "cuisines",
    "rating",
    "approx_cost",
    "budget_band",
    "votes",
)

# --- Phase 2: Groq LLM ---
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "groq").strip().lower()
GROQ_BASE_URL = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.3"))
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "45"))
LLM_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "2048"))


def get_llm_api_key() -> str | None:
    """Prefer GROQ_API_KEY; fall back to LLM_API_KEY. Empty string → None."""
    for name in ("GROQ_API_KEY", "LLM_API_KEY"):
        value = os.getenv(name, "").strip()
        if value:
            return value
    return None


def validate_budget_thresholds() -> None:
    """Raise if budget band thresholds are misconfigured."""
    if BUDGET_LOW_MAX <= 0 or BUDGET_MED_MAX <= 0:
        raise ValueError("BUDGET_LOW_MAX and BUDGET_MED_MAX must be positive")
    if BUDGET_LOW_MAX >= BUDGET_MED_MAX:
        raise ValueError(
            f"BUDGET_LOW_MAX ({BUDGET_LOW_MAX}) must be < "
            f"BUDGET_MED_MAX ({BUDGET_MED_MAX})"
        )


def budget_band_for_cost(approx_cost: float | None) -> str | None:
    """Map numeric cost to low|medium|high using inclusive upper bounds."""
    if approx_cost is None:
        return None
    if approx_cost <= BUDGET_LOW_MAX:
        return "low"
    if approx_cost <= BUDGET_MED_MAX:
        return "medium"
    return "high"
