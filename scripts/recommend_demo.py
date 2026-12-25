"""Phase 2 exit demo: preferences → ranked recommendations (Groq or fallback)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC = PROJECT_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from zomato_rec.config import LLM_MODEL, get_llm_api_key  # noqa: E402
from zomato_rec.data.loader import DataLoadError  # noqa: E402
from zomato_rec.models import BudgetBand, PreferenceRequest  # noqa: E402
from zomato_rec.services.recommend import recommend  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Recommend restaurants via filter + Groq LLM (Phase 2)."
    )
    parser.add_argument("--location", default="Bangalore")
    parser.add_argument(
        "--budget",
        default="medium",
        choices=[b.value for b in BudgetBand],
    )
    parser.add_argument("--cuisine", default="Italian")
    parser.add_argument("--min-rating", type=float, default=4.0)
    parser.add_argument(
        "--additional",
        default="family-friendly, good ambience",
    )
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Force filter-only fallback (skip Groq).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print RecommendationResponse as JSON.",
    )
    args = parser.parse_args()

    try:
        prefs = PreferenceRequest(
            location=args.location,
            budget=args.budget,
            cuisine=args.cuisine,
            min_rating=args.min_rating,
            additional_preferences=args.additional,
            top_k=args.top_k,
        )
        result = recommend(prefs, use_llm=not args.no_llm)
    except (DataLoadError, ValueError) as exc:
        print(f"Recommend demo failed: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(result.model_dump_json(indent=2))
        return 0

    key_state = "set" if get_llm_api_key() else "missing"
    print("Preferences:")
    print(
        f"  location={prefs.location!r} budget={prefs.budget.value} "
        f"cuisine={prefs.cuisine!r} min_rating={prefs.min_rating} top_k={prefs.top_k}"
    )
    print(f"  additional_preferences={prefs.additional_preferences!r}")
    print(
        f"\nMeta: source={result.source} model={result.model or LLM_MODEL} "
        f"prompt_version={result.prompt_version} groq_key={key_state}"
    )
    print(
        f"relaxed_filters={result.relaxed_filters} "
        f"relaxed_steps={result.relaxed_steps}"
    )
    if result.reason:
        print(f"Reason: {result.reason}")
    if result.summary:
        print(f"\nSummary: {result.summary}")

    if not result.recommendations:
        print("\nNo recommendations.")
        return 0

    print(
        f"\n{'rank':<5}{'name':<36}{'rating':>7}{'cost':>8}  explanation"
    )
    print("-" * 110)
    for item in result.recommendations:
        r = item.restaurant
        cost = f"{r.approx_cost:.0f}" if r.approx_cost is not None else "N/A"
        explanation = item.explanation.replace("\n", " ")
        if len(explanation) > 60:
            explanation = explanation[:57] + "..."
        print(
            f"{item.rank:<5}{r.name[:35]:<36}{r.rating:>7.1f}{cost:>8}  {explanation}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
