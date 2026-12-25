"""
Phase 3 — Streamlit UI for restaurant recommendations.

Run:
  streamlit run src/zomato_rec/app/ui.py
"""

from __future__ import annotations

import html
from typing import Any

import streamlit as st
from pydantic import ValidationError

from zomato_rec.config import DEFAULT_TOP_K, LLM_MODEL, get_llm_api_key
from zomato_rec.data.loader import DataLoadError, list_cuisines, list_locations, load_restaurants
from zomato_rec.models import BudgetBand, PreferenceRequest, RecommendationResponse
from zomato_rec.services.recommend import recommend

CUSTOM_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600;9..144,700&family=Source+Sans+3:wght@400;600;700&display=swap');

:root {
  --brand: #cb202d;
  --brand-deep: #8f1520;
  --ink: #1c1412;
  --muted: #5c534e;
  --paper: #faf7f4;
  --card: #ffffff;
  --line: #e8dfd6;
  --ok: #1f6f4a;
  --warn: #9a5b00;
}

html, body, [class*="css"] {
  font-family: "Source Sans 3", sans-serif;
  color: var(--ink);
}

.stApp {
  background:
    radial-gradient(1200px 500px at 10% -10%, #ffe3e0 0%, transparent 55%),
    radial-gradient(900px 400px at 100% 0%, #fff1d6 0%, transparent 50%),
    linear-gradient(180deg, #fffaf7 0%, #f3eee8 100%);
}

.hero {
  padding: 0.5rem 0 1.25rem 0;
}
.hero-brand {
  font-family: "Fraunces", Georgia, serif;
  font-size: clamp(2.2rem, 4vw, 3.2rem);
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--brand);
  margin: 0;
  line-height: 1.05;
}
.hero-sub {
  margin: 0.55rem 0 0 0;
  max-width: 36rem;
  color: var(--muted);
  font-size: 1.05rem;
  line-height: 1.45;
}

.badge-row {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin: 0.85rem 0 0.25rem 0;
}
.badge {
  display: inline-block;
  padding: 0.28rem 0.7rem;
  border-radius: 999px;
  font-size: 0.82rem;
  font-weight: 600;
  border: 1px solid var(--line);
  background: #fff;
}
.badge-llm { color: var(--ok); border-color: #b9e0c9; background: #edf8f1; }
.badge-fallback { color: var(--warn); border-color: #f0d7a8; background: #fff7e8; }
.badge-relaxed { color: var(--brand-deep); border-color: #f0c4c8; background: #fff0f1; }

.summary-box {
  background: var(--card);
  border: 1px solid var(--line);
  border-left: 4px solid var(--brand);
  border-radius: 12px;
  padding: 0.95rem 1.1rem;
  margin: 0.75rem 0 1.1rem 0;
  color: var(--ink);
}

.rec-card {
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 1rem 1.15rem 1.05rem 1.15rem;
  margin-bottom: 0.85rem;
  box-shadow: 0 8px 24px rgba(28, 20, 18, 0.04);
}
.rec-rank {
  font-family: "Fraunces", Georgia, serif;
  color: var(--brand);
  font-weight: 700;
  font-size: 1.35rem;
  margin-right: 0.45rem;
}
.rec-name {
  font-family: "Fraunces", Georgia, serif;
  font-size: 1.25rem;
  font-weight: 700;
  margin: 0;
  display: inline;
}
.rec-meta {
  margin-top: 0.45rem;
  color: var(--muted);
  font-size: 0.95rem;
}
.rec-meta strong { color: var(--ink); font-weight: 600; }
.rec-why {
  margin-top: 0.7rem;
  padding-top: 0.65rem;
  border-top: 1px dashed var(--line);
  color: var(--ink);
  line-height: 1.45;
}
.empty-state {
  background: #fff;
  border: 1px dashed var(--line);
  border-radius: 16px;
  padding: 1.4rem 1.2rem;
  color: var(--muted);
}
div[data-testid="stSidebar"] {
  background: #fff8f5;
  border-right: 1px solid var(--line);
}
"""


def _esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


@st.cache_data(show_spinner=False)
def _load_meta() -> tuple[list[str], list[str], int]:
    frame = load_restaurants()
    locations = list_locations(frame, limit=100)
    cuisines = list_cuisines(frame, limit=100)
    return locations, cuisines, len(frame)


def _render_hero() -> None:
    st.markdown(
        """
        <div class="hero">
          <p class="hero-brand">Zomato Rec</p>
          <p class="hero-sub">
            Tell us where you want to eat, what you crave, and your budget —
            we’ll filter real restaurant data and rank fits with Groq.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_badges(result: RecommendationResponse) -> None:
    badges: list[str] = []
    if result.source == "llm":
        badges.append('<span class="badge badge-llm">Source: Groq LLM</span>')
    else:
        badges.append('<span class="badge badge-fallback">Source: filter fallback</span>')
    if result.relaxed_filters:
        steps = ", ".join(result.relaxed_steps) if result.relaxed_steps else "yes"
        badges.append(
            f'<span class="badge badge-relaxed">Filters relaxed ({_esc(steps)})</span>'
        )
    if result.model:
        badges.append(f'<span class="badge">Model: {_esc(result.model)}</span>')
    st.markdown(
        f'<div class="badge-row">{"".join(badges)}</div>',
        unsafe_allow_html=True,
    )


def _render_results(result: RecommendationResponse) -> None:
    _render_badges(result)

    if result.reason and result.source == "fallback":
        st.info(result.reason)

    if result.summary:
        st.markdown(
            f'<div class="summary-box"><strong>Summary</strong><br/>{_esc(result.summary)}</div>',
            unsafe_allow_html=True,
        )

    if not result.recommendations:
        st.markdown(
            """
            <div class="empty-state">
              <strong>No restaurants matched.</strong><br/>
              Try a broader location (e.g. Bangalore), a different cuisine,
              a lower minimum rating, or another budget band.
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    for item in result.recommendations:
        restaurant = item.restaurant
        cuisine = ", ".join(restaurant.cuisines) if restaurant.cuisines else "N/A"
        cost = (
            f"₹{restaurant.approx_cost:,.0f} for two"
            if restaurant.approx_cost is not None
            else "N/A"
        )
        st.markdown(
            f"""
            <div class="rec-card">
              <span class="rec-rank">#{item.rank}</span>
              <h3 class="rec-name">{_esc(restaurant.name)}</h3>
              <div class="rec-meta">
                <strong>Cuisine:</strong> {_esc(cuisine)}
                &nbsp;·&nbsp; <strong>Rating:</strong> {_esc(f"{restaurant.rating:.1f}")}
                &nbsp;·&nbsp; <strong>Est. cost:</strong> {_esc(cost)}
                &nbsp;·&nbsp; <strong>Area:</strong> {_esc(restaurant.location)}
              </div>
              <div class="rec-why"><strong>Why recommended:</strong> {_esc(item.explanation)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def main() -> None:
    st.set_page_config(
        page_title="Zomato Rec — AI Restaurant Finder",
        page_icon="🍽️",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown(f"<style>{CUSTOM_CSS}</style>", unsafe_allow_html=True)
    _render_hero()

    key_ok = bool(get_llm_api_key())
    if not key_ok:
        st.warning(
            "GROQ_API_KEY is not set in `.env`. Recommendations will use "
            "filter fallback ranking until a key is added."
        )

    try:
        locations, cuisines, row_count = _load_meta()
    except DataLoadError as exc:
        st.error(str(exc))
        st.stop()

    with st.sidebar:
        st.header("Your preferences")
        st.caption(f"{row_count:,} restaurants loaded · model `{LLM_MODEL}`")

        location_options: list[str] = []
        seen_locations: set[str] = set()
        for item in ["Bangalore", "Bengaluru", *locations]:
            key = item.casefold()
            if key in seen_locations:
                continue
            seen_locations.add(key)
            location_options.append(item)

        location_choice = st.selectbox(
            "Location",
            options=location_options,
            index=0,
            help="City or locality (dataset is Bangalore-focused).",
        )
        custom_location = st.text_input(
            "Or type a custom location",
            value="",
            placeholder="e.g. Koramangala",
        )
        location = custom_location.strip() or location_choice

        budget = st.selectbox(
            "Budget",
            options=[band.value for band in BudgetBand],
            index=1,
            help="low ≤ ₹500 · medium ≤ ₹1000 · high > ₹1000 (for two)",
        )

        cuisine_options = ["", *cuisines]
        cuisine_choice = st.selectbox(
            "Cuisine",
            options=cuisine_options,
            index=cuisine_options.index("Italian") if "Italian" in cuisine_options else 0,
            format_func=lambda value: "Any cuisine" if value == "" else value,
        )
        custom_cuisine = st.text_input(
            "Or type a custom cuisine",
            value="",
            placeholder="e.g. Italian",
        )
        cuisine = custom_cuisine.strip() or cuisine_choice

        min_rating = st.slider("Minimum rating", min_value=0.0, max_value=5.0, value=4.0, step=0.1)
        top_k = st.number_input(
            "How many recommendations",
            min_value=1,
            max_value=10,
            value=min(DEFAULT_TOP_K, 5),
            step=1,
        )
        additional = st.text_area(
            "Additional preferences",
            value="family-friendly, good ambience",
            placeholder="e.g. quiet, quick service, rooftop",
            help="Soft signals for the LLM (ignored by the hard filter).",
        )
        force_fallback = st.checkbox("Skip LLM (filter only)", value=False)

        submitted = st.button("Find restaurants", type="primary", use_container_width=True)

    if submitted:
        try:
            prefs = PreferenceRequest(
                location=location,
                budget=budget,
                cuisine=cuisine,
                min_rating=float(min_rating),
                additional_preferences=additional,
                top_k=int(top_k),
            )
        except ValidationError as exc:
            st.error("Please fix the form inputs.")
            st.code(str(exc))
            return

        try:
            with st.spinner("Filtering restaurants and asking Groq to rank…"):
                result = recommend(prefs, use_llm=not force_fallback)
        except DataLoadError as exc:
            st.error(str(exc))
            return
        except Exception as exc:  # noqa: BLE001 — show friendly UI error
            st.error("Something went wrong while generating recommendations.")
            st.caption(str(exc))
            return

        st.session_state["last_result"] = result
        st.session_state["last_prefs"] = prefs.model_dump()

    if "last_result" in st.session_state:
        prefs_dump = st.session_state.get("last_prefs", {})
        st.subheader("Recommendations")
        st.caption(
            f"For {prefs_dump.get('location', '?')} · "
            f"{prefs_dump.get('budget', '?')} budget · "
            f"{prefs_dump.get('cuisine') or 'any cuisine'} · "
            f"rating ≥ {prefs_dump.get('min_rating', '?')}"
        )
        _render_results(st.session_state["last_result"])
    else:
        st.info("Set your preferences in the sidebar, then click **Find restaurants**.")


if __name__ == "__main__":
    main()
