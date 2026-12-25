# Architecture

## AI-Powered Restaurant Recommendation System (Zomato Use Case)

This document defines the system architecture for building the application described in [ProblemStatement.md](./ProblemStatement.md): an LLM-assisted restaurant recommender that filters a real Zomato dataset by user preferences and returns ranked, explained suggestions.

---

## 1. Goals and Constraints

### Functional goals

| Goal | How architecture supports it |
|------|------------------------------|
| Capture user preferences | Structured preference schema + UI/API input validation |
| Use real restaurant data | Hugging Face dataset ingestion + local/processed store |
| Personalized LLM recommendations | Filter-then-prompt pipeline (deterministic filter + LLM rank/explain) |
| Clear user-facing results | Typed recommendation response model rendered in UI |

### Non-functional goals

- **Latency**: Prefer filtering first so the LLM sees a small candidate set (e.g., top 20–50), not the full dataset.
- **Cost control**: Bound tokens by sending only filtered candidates and a fixed output schema.
- **Reliability**: Graceful fallback when the LLM fails (show filtered list sorted by rating/cost).
- **Reproducibility**: Version prompts, model name, and preprocessing steps.
- **Simplicity**: Single-service app suitable for a first project; avoid microservices unless needed later.

---

## 2. High-Level Architecture

The system follows a **filter → enrich → recommend → display** pipeline.

```text
┌─────────────┐     ┌──────────────────┐     ┌─────────────────────┐
│  User UI /  │────▶│  API / App       │────▶│  Preference          │
│  Client     │◀────│  Layer           │     │  Validator           │
└─────────────┘     └────────┬─────────┘     └──────────┬──────────┘
                             │                          │
                             ▼                          ▼
                    ┌──────────────────┐     ┌─────────────────────┐
                    │  Recommendation  │◀────│  Restaurant Filter  │
                    │  Orchestrator    │     │  (structured query) │
                    └────────┬─────────┘     └──────────▲──────────┘
                             │                          │
               ┌─────────────┼─────────────┐            │
               ▼             ▼             ▼            │
        ┌──────────┐  ┌──────────┐  ┌──────────┐ ┌──────┴──────┐
        │ Prompt   │  │ LLM      │  │ Response │ │ Processed   │
        │ Builder  │─▶│ Client   │─▶│ Parser   │ │ Restaurant  │
        └──────────┘  └──────────┘  └────┬─────┘ │ Store       │
                                         │       └──────▲──────┘
                                         ▼              │
                                  ┌──────────┐   ┌──────┴──────┐
                                  │ Output   │   │ Data        │
                                  │ Formatter│   │ Ingestion   │
                                  └──────────┘   │ Pipeline    │
                                                 └──────▲──────┘
                                                        │
                                                 Hugging Face
                                                 Zomato Dataset
```

### Design principle: hybrid retrieval

1. **Structured filtering** (rules/SQL/pandas) handles hard constraints: location, budget band, cuisine, min rating.
2. **LLM reasoning** handles soft preferences and ranking: “family-friendly”, “quick service”, trade-offs, natural-language explanations.

This keeps recommendations grounded in real rows while using the LLM for judgment and wording—not as a database.

---

## 3. System Components

### 3.1 Data Ingestion Layer

**Responsibility**: Load the Hugging Face dataset, clean it, and persist a project-ready table.

**Source**: [ManikaSaini/zomato-restaurant-recommendations](https://huggingface.co/datasets/ManikaSaini/zomato-restaurant-recommendation)

**Pipeline stages**

1. **Download / load** via `datasets` (Hugging Face) or a one-time export to CSV/Parquet.
2. **Schema mapping** — normalize column names to an internal model (see §5).
3. **Cleaning**
   - Drop rows missing name, location, or rating when unusable
   - Normalize cuisine strings (split multi-cuisine, lowercase/canonical tokens)
   - Parse cost into numeric `approx_cost` (INR or as available)
   - Coerce ratings to float; clamp/validate ranges
   - Deduplicate near-identical rows if present
4. **Enrichment (optional)**
   - Derive `budget_band` from cost percentiles or fixed thresholds (low / medium / high)
   - Derive searchable `cuisine_list`
   - Add `city` / `locality` if only a combined location field exists
5. **Persist** to Parquet/SQLite/CSV for fast local queries at runtime

**Outputs**

- `data/raw/` — untouched download
- `data/processed/restaurants.parquet` (or `.csv` / SQLite)
- `data/processed/schema.json` — column dictionary and budget thresholds

**When it runs**: Offline/script at setup (`scripts/ingest.py`), not on every user request.

---

### 3.2 Preference / User Input Layer

**Responsibility**: Collect and validate what the user wants.

**Preference schema**

```json
{
  "location": "Bangalore",
  "budget": "medium",
  "cuisine": "Italian",
  "min_rating": 4.0,
  "additional_preferences": "family-friendly, quiet ambience",
  "top_k": 5
}
```

| Field | Type | Notes |
|-------|------|--------|
| `location` | string | City or area; fuzzy/partial match against dataset |
| `budget` | enum: `low` \| `medium` \| `high` | Mapped to cost ranges from ingestion |
| `cuisine` | string | Matched against cuisine tokens |
| `min_rating` | float | Hard filter |
| `additional_preferences` | string (optional) | Soft signals for the LLM only |
| `top_k` | int | Default 5; max recommendations to return |

**Validation rules**

- Required: `location` (or allow “any” if product choice)
- `budget` must be one of the three bands
- `min_rating` in a sensible range (e.g., 0–5)
- Truncate `additional_preferences` to a max length for prompt safety

**UI options**

- Form controls for structured fields + textarea for free-text preferences
- Streamlit / Gradio for fastest MVP; FastAPI + React/Next for a fuller product feel

---

### 3.3 Integration Layer (Filter + Prompt Prep)

**Responsibility**: Turn preferences into a small, relevant candidate set and a structured LLM prompt payload.

#### A. Restaurant Filter

Apply hard constraints in order:

1. Location match (city/area contains / equals, case-insensitive)
2. Cuisine contains preferred cuisine token
3. Rating ≥ `min_rating`
4. Cost within budget band thresholds

Then:

- Sort by rating (desc), then cost (asc) as a deterministic pre-rank
- Cap candidates at `N` (recommended: **20–30**) before LLM
- If zero matches, relax stepwise (e.g., drop cuisine, then widen budget) and flag `relaxed_filters` in the response

#### B. Prompt Builder

Build a prompt with:

1. **System role**: You are a restaurant recommendation assistant; only use provided restaurants; do not invent venues.
2. **User preferences** (JSON or bullet list)
3. **Candidate restaurants** (compact JSON array of allowed fields only)
4. **Output contract**: ranked list with explanations + optional summary, in JSON

**Token hygiene**

- Send only: `id`, `name`, `location`, `cuisines`, `rating`, `approx_cost`, optional short notes
- Omit long review text unless truncated and necessary
- Ask for JSON-only output for reliable parsing

---

### 3.4 Recommendation Engine (LLM)

**Responsibility**: Rank candidates, explain fit, optionally summarize.

**LLM tasks**

| Task | Description |
|------|-------------|
| Rank | Order candidates for this user |
| Explain | 1–2 sentences per pick citing preference fit |
| Summarize | Short overview of the set (optional) |

**Client design**

- Abstract `LLMClient` interface: `complete(system, user) -> str`
- Implementations: OpenAI-compatible API, Anthropic, local Ollama, etc.
- Config via env: `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_TEMPERATURE` (low, e.g. 0.2–0.4)

**Response parser**

- Parse JSON; validate against a Pydantic/Zod schema
- Ensure every returned restaurant `id` exists in the candidate set (anti-hallucination guard)
- On parse failure: retry once with a “fix JSON” repair prompt, else fallback to top-`k` by rating

**Fallback path**

```text
LLM success → ranked + explained recommendations
LLM failure → filtered candidates sorted by rating/cost, explanation = "Matched your filters"
```

---

### 3.5 Output Display Layer

**Responsibility**: Present top recommendations clearly.

**Per recommendation card / row**

| Field | Source |
|-------|--------|
| Restaurant Name | Dataset |
| Cuisine | Dataset |
| Rating | Dataset |
| Estimated Cost | Dataset (`approx_cost` / budget band) |
| Why recommended | LLM explanation |
| Rank | LLM (or filter order on fallback) |

**Optional extras**

- Overall summary paragraph from LLM
- Badge when filters were relaxed
- Link/id for deeper detail later

---

## 4. End-to-End Request Flow

```text
1. User submits preferences via UI
2. API validates PreferenceRequest
3. Filter service queries processed restaurant store
4. Orchestrator builds prompt with ≤ N candidates
5. LLM client returns ranked JSON
6. Parser validates IDs + schema
7. Formatter merges LLM text with full restaurant fields
8. UI renders top_k recommendations (+ summary)
```

**Sequence (logical)**

```text
User → UI → API → Validator → Filter → Store
                              ↓
                         PromptBuilder → LLM → Parser
                              ↓
                         Formatter → API → UI
```

---

## 5. Data Model

### 5.1 Internal restaurant record

```text
Restaurant
├── id: string                 # stable unique key
├── name: string
├── location: string           # city / area as available
├── city: string | null
├── cuisines: list[string]
├── rating: float
├── approx_cost: float | null  # for two people or as in dataset
├── budget_band: low|medium|high
├── votes: int | null          # if present in dataset
└── raw: dict | null           # optional original fields for debugging
```

### 5.2 Recommendation response

```text
RecommendationResponse
├── preferences: PreferenceRequest
├── relaxed_filters: bool
├── summary: string | null
├── source: "llm" | "fallback"
└── recommendations: list[
      ├── rank: int
      ├── restaurant: Restaurant (subset for display)
      └── explanation: string
    ]
```

Map Hugging Face columns → this model during ingestion; keep a mapping table in code so dataset drift is easy to fix.

---

## 6. Suggested Project Structure

```text
Zomato_1stproject/
├── ProblemStatement.md
├── architecture.md
├── README.md
├── .env.example
├── requirements.txt          # or pyproject.toml
├── data/
│   ├── raw/
│   └── processed/
├── scripts/
│   └── ingest.py             # one-time HF load + clean + save
├── src/
│   └── zomato_rec/
│       ├── __init__.py
│       ├── config.py         # env, paths, budget thresholds, N, top_k
│       ├── models.py         # Pydantic models
│       ├── data/
│       │   ├── loader.py     # read processed store
│       │   └── filter.py     # preference → candidates
│       ├── llm/
│       │   ├── client.py     # LLMClient interface + provider
│       │   ├── prompts.py    # system/user templates
│       │   └── parser.py     # JSON parse + ID validation
│       ├── services/
│       │   └── recommend.py  # orchestrator
│       └── app/
│           ├── api.py        # FastAPI routes (optional)
│           └── ui.py         # Streamlit/Gradio entry (MVP)
└── tests/
    ├── test_filter.py
    ├── test_parser.py
    └── test_recommend_fallback.py
```

**MVP path**: `scripts/ingest.py` + `services/recommend.py` + Streamlit UI.  
**Next step**: expose `POST /recommend` via FastAPI and keep the same orchestrator.

---

## 7. Technology Stack (Recommended)

| Layer | Choice | Rationale |
|-------|--------|-----------|
| Language | Python 3.11+ | Best fit for HF datasets + LLM SDKs |
| Data | `datasets`, `pandas`, Parquet/SQLite | Simple local analytics store |
| Validation | Pydantic v2 | Shared request/response models |
| LLM | OpenAI-compatible API or Anthropic | Easy JSON-mode / structured output |
| API (optional) | FastAPI | Clean `/recommend` contract |
| UI (MVP) | Streamlit | Fast form + results |
| Config | `python-dotenv` | API keys not in source |
| Tests | pytest | Filter + parser + fallback |

Alternatives (acceptable): Gradio UI; DuckDB instead of pandas filters; LangChain/LlamaIndex only if abstractions stay thin—core logic should not depend on a heavy framework.

---

## 8. Prompt Architecture

### System prompt (intent)

- Act as a recommendation assistant for Zomato-like data
- Use **only** restaurants in the candidate list
- Respect hard constraints already applied; use soft preferences for ranking
- Return **valid JSON** matching the schema; no markdown fences unless required by the client

### User prompt skeleton

```text
User preferences:
{preferences_json}

Candidate restaurants:
{candidates_json}

Return JSON:
{
  "summary": "...",
  "recommendations": [
    {
      "id": "<candidate id>",
      "rank": 1,
      "explanation": "..."
    }
  ]
}

Rules:
- Return at most {top_k} items
- Every id must come from the candidate list
- Prefer higher rating when preferences are equally met
- Prefer cost closer to the user's budget band when tied
```

### Prompt versioning

- Keep templates in `prompts.py` with `PROMPT_VERSION = "v1"`
- Log version + model name with each recommendation for debugging

---

## 9. API Contract (If Using FastAPI)

### `POST /recommend`

**Request body**: Preference schema (§3.2)

**Response body**: Recommendation response (§5.2)

### `GET /health`

Liveness check; optionally verify processed data file exists.

### `GET /meta` (optional)

Budget thresholds, available sample cities/cuisines for UI dropdowns.

---

## 10. Configuration

| Variable | Purpose |
|----------|---------|
| `LLM_API_KEY` | Provider credentials |
| `LLM_MODEL` | Model id |
| `LLM_PROVIDER` | openai / anthropic / ollama |
| `DATA_PATH` | Path to processed restaurants file |
| `CANDIDATE_LIMIT` | Max restaurants sent to LLM (default 25) |
| `DEFAULT_TOP_K` | Default recommendations (default 5) |
| `BUDGET_LOW_MAX` / `BUDGET_MED_MAX` | Cost cutoffs for bands |

Never commit real keys; ship `.env.example` only.

---

## 11. Error Handling and Resilience

| Scenario | Behavior |
|----------|----------|
| Invalid preferences | 400 + field errors |
| Empty filter result after relax | Friendly empty state + suggestions to broaden search |
| LLM timeout / 5xx | Fallback ranking; set `source: "fallback"` |
| Malformed LLM JSON | One repair retry, then fallback |
| Hallucinated restaurant id | Drop invalid rows; if empty, fallback |
| Missing processed data | Startup error pointing to `scripts/ingest.py` |

---

## 12. Security and Privacy

- Treat API keys as secrets (env / secret manager)
- Do not log full prompts if they contain PII; preferences are usually non-sensitive but still minimize retention
- Sanitize free-text `additional_preferences` length; do not execute user text as code
- Rate-limit public `/recommend` if deployed

---

## 13. Testing Strategy

| Layer | What to test |
|-------|----------------|
| Ingestion | Column mapping, budget band assignment, null handling |
| Filter | Location/cuisine/rating/budget combinations; empty + relax path |
| Parser | Valid JSON, missing fields, unknown ids |
| Orchestrator | LLM mock → happy path; LLM error → fallback |
| UI/API | Contract tests for request/response shapes |

Use a tiny fixture CSV of 10–20 restaurants for unit tests so CI does not need Hugging Face or an LLM key.

---

## 14. Deployment Topology (Later)

**Local / demo**

```text
Browser → Streamlit/FastAPI (one process) → local Parquet → cloud LLM API
```

**Simple hosted**

```text
Browser → Container (API + UI) → volume/ Persisted Parquet → LLM provider
```

No separate vector DB is required for the stated problem (structured filter + LLM). Add embeddings later only if you need semantic search over reviews or dish text.

---

## 15. Implementation Phases

| Phase | Deliverable |
|-------|-------------|
| **P0 – Data** | Ingest script, processed file, restaurant model |
| **P1 – Filter** | Preference → candidates without LLM |
| **P2 – LLM** | Prompt + client + parser + explanations |
| **P3 – UI** | Preference form + recommendation display |
| **P4 – Hardening** | Fallback, tests, config, README |

Each phase should leave a runnable slice of the product (e.g., P1 can already show filtered tables in Streamlit).

---

## 16. Architecture Decision Summary

1. **Hybrid filter + LLM**, not LLM-over-full-dataset — accuracy, cost, and latency.
2. **Processed local store** after HF ingestion — predictable offline/runtime behavior.
3. **Strict JSON output + id validation** — reduce hallucinations.
4. **Deterministic fallback** — app remains useful when the LLM is down.
5. **Thin orchestrator** — same core for Streamlit MVP and FastAPI later.

---

## 17. Out of Scope (Initial Version)

- User accounts, history, or collaborative filtering
- Live Zomato/Google Maps APIs
- Real-time booking or payments
- Multi-agent workflows
- Fine-tuning a custom model on Zomato data

These can extend the same orchestrator later without rewriting the filter or data layers.
