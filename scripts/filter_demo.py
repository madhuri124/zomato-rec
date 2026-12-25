"""Phase 1 exit demo: preferences → candidate restaurants (no LLM)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC = PROJECT_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from zomato_rec.data.filter import filter_restaurants  # noqa: E402
from zomato_rec.data.loader import DataLoadError, load_restaurants  # noqa: E402
from zomato_rec.models import BudgetBand, PreferenceRequest  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Filter restaurants by preferences (Phase 1, no LLM)."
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
        default="family-friendly",
        help="Accepted but ignored by the filter (LLM-only later).",
    )
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print FilterResult as JSON.",
    )
    parser.add_argument(
        "--no-relax",
        action="store_true",
        help="Disable filter relaxation when empty.",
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
        frame = load_restaurants()
        result = filter_restaurants(
            prefs,
            frame,
            relax=not args.no_relax,
        )
    except (DataLoadError, ValueError) as exc:
        print(f"Filter demo failed: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(result.model_dump_json(indent=2))
        return 0

    print("Preferences:")
    print(
        f"  location={prefs.location!r} budget={prefs.budget.value} "
        f"cuisine={prefs.cuisine!r} min_rating={prefs.min_rating} top_k={prefs.top_k}"
    )
    print(
        f"  additional_preferences={prefs.additional_preferences!r} "
        "(ignored by filter)"
    )
    print(
        f"\nResults: {len(result.candidates)} candidates | "
        f"relaxed_filters={result.relaxed_filters} | "
        f"relaxed_steps={result.relaxed_steps}"
    )
    if result.reason:
        print(f"Reason: {result.reason}")
        return 0

    print(
        f"\n{'rank':<5}{'name':<40}{'cuisines':<36}{'rating':>7}{'cost':>8}"
    )
    print("-" * 100)
    for idx, restaurant in enumerate(result.candidates, start=1):
        cuisine_str = ", ".join(restaurant.cuisines[:3])
        if len(restaurant.cuisines) > 3:
            cuisine_str += ",…"
        cost = (
            f"{restaurant.approx_cost:.0f}"
            if restaurant.approx_cost is not None
            else "N/A"
        )
        print(
            f"{idx:<5}{restaurant.name[:39]:<40}{cuisine_str[:35]:<36}"
            f"{restaurant.rating:>7.1f}{cost:>8}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
