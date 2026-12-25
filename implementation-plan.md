# Implementation Plan

## AI-Powered Restaurant Recommendation System (Zomato Use Case)

Phase-wise plan to build the system defined in [ProblemStatement.md](./ProblemStatement.md) and [architecture.md](./architecture.md).

**Approach**: each phase ends with something runnable. Prefer the hybrid **filter → LLM → display** path; keep FastAPI optional until after the Streamlit MVP works.

---

## Overview

| Phase | Name | Goal | Depends on |
|-------|------|------|------------|
| **P0** | Project bootstrap & data | Repo layout + ingested/processed restaurant store | — |
| **P1** | Preferences & filter | Hard-constraint candidate list (no LLM yet) | P0 |
| **P2** | LLM recommendation engine | Rank, explain, summarize with validation + fallback | P1 |
| **P3** | User interface | Preference form + clear recommendation display | P2 |
| **P4** | Hardening & docs | Tests, config polish, README, optional API | P3 |

```mermaid
flowchart LR
    P0["P0 Data ingest"] --> P1["P1 Structured filter"]
    P1 --> P2["P2 Groq LLM rank"]
    P2 --> P3["P3 Streamlit UI"]
    P3 --> P4["P4 Tests, docs, optional API"]
```

**Out of scope for this plan** (per architecture): user accounts, live booking APIs, collaborative filtering, fine-tuning, vector DB.

---

## System diagrams

### High-level architecture

Hybrid design: **structured filter first**, then **Groq LLM** ranks/explains a small candidate set. UI and API both call the same orchestrator.

```mermaid
flowchart TB
    subgraph Clients
        UI["Web UI<br/>HTML / Streamlit"]
        API["FastAPI<br/>POST /recommend"]
    end

    subgraph App["zomato_rec application"]
        Pref["Preference validation<br/>Pydantic models"]
        Orch["Recommendation orchestrator"]
        Filter["Structured filter<br/>location · cuisine · rating · budget"]
        Prompt["Prompt builder"]
        Parser["JSON parser + id guards"]
        Fallback["Deterministic fallback<br/>rating / cost sort"]
    end

    subgraph Data
        Store[("Processed store<br/>restaurants.parquet")]
        Ingest["Ingest script<br/>P0 — offline"]
        HF["Hugging Face<br/>Zomato dataset"]
    end

    subgraph External
        Groq["Groq LLM<br/>openai/gpt-oss-120b"]
    end

    UI --> Pref
    API --> Pref
    Pref --> Orch
    Orch --> Filter
    Filter --> Store
    Orch --> Prompt
    Prompt --> Groq
    Groq --> Parser
    Parser -->|valid ranks| Orch
    Parser -->|invalid / error| Fallback
    Fallback --> Orch
    Orch --> UI
    Orch --> API

    HF --> Ingest --> Store
```

### Package layout

Runtime code stays in `src/zomato_rec/`. Hugging Face is only used by the offline ingest script.

```mermaid
flowchart TB
    subgraph Scripts
        Ingest["scripts/ingest.py"]
    end

    subgraph Package["src/zomato_rec"]
        Config["config.py"]
        Models["models.py"]
        Loader["data/loader.py"]
        Filter["data/filter.py"]
        Client["llm/client.py"]
        Prompts["llm/prompts.py"]
        Parser["llm/parser.py"]
        Rec["services/recommend.py"]
        UI["app/ui.py"]
        API["app/api.py"]
    end

    Store[("restaurants.parquet")]

    Ingest --> Store
    UI --> Rec
    API --> Rec
    Rec --> Models
    Rec --> Filter
    Rec --> Prompts
    Rec --> Client
    Rec --> Parser
    Filter --> Loader
    Loader --> Store
    Rec --> Config
    Filter --> Config
    Client --> Config
```

### Data model

Shared Pydantic shapes used by filter, LLM, UI, and API.

```mermaid
erDiagram
    PREFERENCE_REQUEST ||--|| RECOMMENDATION_RESPONSE : produces
    RECOMMENDATION_RESPONSE ||--o{ RECOMMENDATION_ITEM : contains
    RECOMMENDATION_ITEM }o--|| RESTAURANT : references
    RESTAURANT {
        string id
        string name
        string location
        string city
        string cuisines
        float rating
        float approx_cost
        string budget_band
        int votes
    }
    PREFERENCE_REQUEST {
        string location
        string budget
        string cuisine
        float min_rating
        string additional_preferences
        int top_k
    }
    RECOMMENDATION_RESPONSE {
        bool relaxed_filters
        string summary
        string source
    }
    RECOMMENDATION_ITEM {
        int rank
        string explanation
    }
```

**Phase mapping**

| Diagram piece | Phase |
|---------------|-------|
| HF → ingest → Parquet | P0 |
| Preference validation + filter | P1 |
| Prompt → Groq → parser → fallback | P2 |
| Web UI / Streamlit | P3 |
| FastAPI, tests, docs | P4 |

### Sequence diagram (recommend request)

Happy path and fallback when Groq is unavailable or returns bad JSON.

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant UI as Web UI / API
    participant Orch as recommend()
    participant Filter as Structured filter
    participant Store as Parquet store
    participant Prompt as Prompt builder
    participant Groq as Groq LLM
    participant Parser as JSON parser

    User->>UI: Submit preferences<br/>(location, budget, cuisine, rating, extras)
    UI->>Orch: PreferenceRequest
    Orch->>Filter: apply hard filters
    Filter->>Store: query candidates
    Store-->>Filter: matching rows
    Filter-->>Orch: candidates at most CANDIDATE_LIMIT<br/>(optional relax steps)

    alt No candidates
        Orch-->>UI: empty RecommendationResponse
        UI-->>User: broaden filters message
    else Candidates found
        Orch->>Prompt: prefs + compact candidate JSON
        Prompt-->>Orch: system + user messages

        alt Groq key present
            Orch->>Groq: chat.completions
            alt Valid JSON + known ids
                Groq-->>Orch: ranked JSON
                Orch->>Parser: validate / drop hallucinations
                Parser-->>Orch: ranked ids + explanations
                Orch-->>UI: source=llm (+ summary)
            else Provider error or bad JSON
                Groq-->>Orch: error / malformed text
                Note over Orch,Parser: one JSON repair retry, then fallback
                Orch-->>UI: source=fallback<br/>(top_k by rating/cost)
            end
        else Missing API key or use_llm=false
            Orch-->>UI: source=fallback
        end

        UI-->>User: Show name, cuisine, rating,<br/>cost, explanations
    end
```

---

## Phase 0 — Project Bootstrap & Data Ingestion

### Objective

Create the Python project skeleton and a one-time pipeline that loads the Hugging Face Zomato dataset, cleans it, and writes a processed restaurant file used by all later phases.

```mermaid
flowchart TD
    HF["Hugging Face Zomato dataset"] --> Load["Load with datasets"]
    Load --> Map["Map columns to internal schema"]
    Map --> Clean["Clean nulls, ratings, costs, cuisines"]
    Clean --> Dedupe["Dedupe near-identical rows"]
    Dedupe --> Band["Assign budget_band from cost"]
    Band --> Write["Write data/processed/restaurants.parquet"]
    Write --> Smoke["Smoke check columns and sample rows"]
```

### Deliverables

- Project folders matching architecture §6
- `requirements.txt` (or `pyproject.toml`) with core deps
- `.env.example` (no secrets)
- `src/zomato_rec/models.py` — `Restaurant` (and stubs for preferences/response if useful)
- `src/zomato_rec/config.py` — paths, budget thresholds
- `scripts/ingest.py` — download → clean → save
- `data/processed/restaurants.parquet` (or CSV/SQLite)
- Optional: `data/processed/schema.json` documenting columns and budget cutoffs

### Tasks

1. **Scaffold**
   - Create `src/zomato_rec/`, `scripts/`, `data/raw/`, `data/processed/`, `tests/`
   - Add `__init__.py` files and make the package importable (`pip install -e .` or `PYTHONPATH=src`)
2. **Dependencies**
   - Pin: `datasets`, `pandas`, `pyarrow` (if Parquet), `pydantic`, `python-dotenv`
   - Leave LLM/UI packages for later phases if you want a thinner P0 install
3. **Models & config**
   - Define `Restaurant` fields: `id`, `name`, `location`, `city`, `cuisines`, `rating`, `approx_cost`, `budget_band`, `votes`
   - Centralize `DATA_PATH`, `BUDGET_LOW_MAX`, `BUDGET_MED_MAX`
4. **Ingest script**
   - Load [ManikaSaini/zomato-restaurant-recommendation](https://huggingface.co/datasets/ManikaSaini/zomato-restaurant-recommendation)
   - Map HF columns → internal schema (keep an explicit mapping dict)
   - Clean: nulls, cuisine split/normalize, numeric cost/rating, dedupe if needed
   - Assign `budget_band` from cost thresholds or percentiles
   - Write processed file; print row count and sample rows
5. **Smoke check**
   - Re-run ingest (idempotent overwrite OK)
   - Confirm required columns exist and ratings/costs parse

### Acceptance criteria

- [ ] `python scripts/ingest.py` completes without manual file edits
- [ ] Processed store has usable rows with name, location, cuisine(s), rating, cost/band
- [ ] `Restaurant` model can validate a sample row from the processed file
- [ ] Raw vs processed separation is clear under `data/`

### Exit demo

Print 5 sample restaurants from the processed file in the terminal.

---

## Phase 1 — Preferences & Structured Filter

### Objective

Accept user preferences and return a capped candidate list using **only** deterministic filters—no LLM. This proves the integration layer’s hard-constraint path.

```mermaid
flowchart TD
    Prefs["PreferenceRequest"] --> Loc["Match location"]
    Loc --> Cui["Match cuisine token"]
    Cui --> Rat["Keep rating >= min_rating"]
    Rat --> Bud["Keep cost inside budget band"]
    Bud --> Sort["Sort rating desc, then cost asc"]
    Sort --> Cap["Cap at CANDIDATE_LIMIT"]
    Cap --> Hits{"Any candidates?"}
    Hits -->|yes| Out["Return candidate list"]
    Hits -->|no| Relax["Relax: drop cuisine, widen budget, lower rating floor"]
    Relax --> After{"Hits after relax?"}
    After -->|yes| OutR["Return candidates with relaxed_filters=true"]
    After -->|no| Empty["Return explicit empty result"]
```

### Deliverables

- `PreferenceRequest` in `models.py` (location, budget, cuisine, min_rating, additional_preferences, top_k)
- `src/zomato_rec/data/loader.py` — load processed store into DataFrame / records
- `src/zomato_rec/data/filter.py` — apply filters, sort, cap, optional relax
- Simple CLI or notebook/script to query candidates (optional but recommended)
- Fixture dataset under `tests/fixtures/` (10–20 rows) for unit tests later

### Tasks

1. **Preference validation**
   - Pydantic model with enums for `budget` (`low` | `medium` | `high`)
   - Bounds for `min_rating` and `top_k`; max length on free-text preferences
2. **Loader**
   - Read Parquet/CSV once; helper to list sample cities/cuisines (useful for UI later)
3. **Filter logic** (order matters)
   - Location match (case-insensitive contains/equals)
   - Cuisine token match
   - `rating >= min_rating`
   - Cost within budget band
   - Sort: rating desc, then cost asc
   - Cap at `CANDIDATE_LIMIT` (default 25)
4. **Empty-result relaxation**
   - If zero hits: drop cuisine → widen budget → lower rating floor (document the order)
   - Return `relaxed_filters: bool` alongside candidates
5. **Manual verification**
   - Try known cities/cuisines from the dataset; confirm counts look sane

### Acceptance criteria

- [ ] Given valid preferences, filter returns ≤ `CANDIDATE_LIMIT` restaurants
- [ ] Hard constraints are enforced when enough data exists
- [ ] Zero-match path either relaxes filters or returns an explicit empty result
- [ ] `additional_preferences` is accepted but **ignored** by the filter (LLM-only later)

### Exit demo

CLI or short script:

```text
prefs → N candidate restaurants (name, cuisine, rating, cost)
```

---

## Phase 2 — LLM Recommendation Engine (Groq)

### Objective

Turn filtered candidates into ranked, explained recommendations via **Groq** (OpenAI-compatible Chat Completions API), with JSON parsing, id validation, and deterministic fallback.

```mermaid
flowchart TD
    Cands["Filtered candidates"] --> Prompt["Build system and user prompt"]
    Prompt --> Key{"GROQ_API_KEY present and use_llm?"}
    Key -->|no| Fallback["Fallback: top_k by rating then cost"]
    Key -->|yes| Groq["Groq chat.completions"]
    Groq --> Parse["Parse JSON with Pydantic"]
    Parse --> Valid{"Valid JSON?"}
    Valid -->|no| Repair["One JSON repair retry"]
    Repair --> Retry{"Valid after retry?"}
    Retry -->|no| Fallback
    Retry -->|yes| Ids["Drop ids not in candidate set"]
    Valid -->|yes| Ids
    Ids --> Left{"Any valid ids left?"}
    Left -->|yes| LLM["source=llm with ranks and explanations"]
    Left -->|no| Fallback
    Fallback --> Resp["RecommendationResponse"]
    LLM --> Resp
```

### LLM choice

| Item | Value |
|------|--------|
| Provider | **Groq** (`LLM_PROVIDER=groq`) |
| API style | OpenAI-compatible (`base_url` → `https://api.groq.com/openai/v1`) |
| SDK | `openai` Python package pointed at Groq, or `groq` official SDK |
| Default model | `openai/gpt-oss-120b` (override via `LLM_MODEL`) |
| Auth | `GROQ_API_KEY` (preferred) or `LLM_API_KEY` |
| Temperature | Low (≈ 0.2–0.4) for stabler JSON ranking |

Get a key from [Groq Console](https://console.groq.com/). Keep the `LLMClient` interface so another OpenAI-compatible provider can be swapped later without changing the orchestrator.

### Deliverables

- `src/zomato_rec/llm/client.py` — `LLMClient` interface + **Groq** implementation
- `src/zomato_rec/llm/prompts.py` — versioned system/user templates (`PROMPT_VERSION`)
- `src/zomato_rec/llm/parser.py` — JSON parse + candidate id checks
- `src/zomato_rec/services/recommend.py` — orchestrator
- `RecommendationResponse` model (`summary`, `source`, ranked items + explanations)
- Env wiring: `LLM_PROVIDER=groq`, `GROQ_API_KEY` / `LLM_API_KEY`, `LLM_MODEL`, temperature
- Dependency: add `openai` (or `groq`) to `requirements.txt` / `pyproject.toml`

### Tasks

1. **Prompt design**
   - System: only use provided restaurants; JSON-only output; no invented venues
   - User: preferences JSON + compact candidate JSON + output schema + `top_k` rules
   - Send only compact fields (`id`, `name`, `location`, `cuisines`, `rating`, `approx_cost`)
   - Prefer models on Groq that follow instructions well for structured JSON
2. **Groq LLM client**
   - `complete(system, user) -> str`
   - Implement Groq via OpenAI-compatible client:
     - `base_url="https://api.groq.com/openai/v1"`
     - `api_key` from `GROQ_API_KEY` or `LLM_API_KEY`
     - `model` from `LLM_MODEL` (default `openai/gpt-oss-120b`)
   - Low temperature (≈ 0.2–0.4); set a request timeout
   - Keep interface swappable; default provider remains `groq`
3. **Parser & guards**
   - Parse JSON; validate with Pydantic
   - Drop recommendations whose `id` is not in the candidate set
   - On failure: one “repair JSON” retry, then fallback
4. **Orchestrator**
   - validate prefs → filter → prompt → Groq LLM → parse → merge full restaurant fields
   - Fallback: top `top_k` by filter sort; explanation = matched filters; `source: "fallback"`
5. **Wire secrets**
   - Load `.env`; never commit real keys
   - Document in `.env.example`:
     - `LLM_PROVIDER=groq`
     - `GROQ_API_KEY=`
     - `LLM_MODEL=openai/gpt-oss-120b`

### Acceptance criteria

- [ ] Happy path with a valid Groq key returns ≤ `top_k` items with name, cuisine, rating, cost, explanation
- [ ] Optional `summary` string when the model provides one
- [ ] Hallucinated ids never appear in the final list
- [ ] Missing/invalid Groq key or API failure still returns a usable fallback list
- [ ] Prompt version and Groq model name are available for logging/debug

### Exit demo

Same preferences as P1, but output includes ranks, explanations, and `source: llm` when `GROQ_API_KEY` is set (or `source: fallback` if no key / Groq error).

---

## Phase 3 — User Interface (Output Display)

### Objective

Let a non-technical user enter preferences and see clear top recommendations—fulfilling the problem statement’s input and display requirements.

```mermaid
flowchart TD
    Form["Preference form"] --> Submit["User submits"]
    Submit --> Valid{"Pydantic validation ok?"}
    Valid -->|no| Errors["Show field errors inline"]
    Valid -->|yes| Rec["Call recommend()"]
    Rec --> Wait["Show spinner while LLM runs"]
    Wait --> Empty{"Empty result?"}
    Empty -->|yes| Guide["Ask user to broaden location, cuisine, or budget"]
    Empty -->|no| Cards["Show ranked cards: name, cuisine, rating, cost, explanation"]
    Cards --> Flags["Show source and relaxed_filters when relevant"]
```

### Deliverables

- `src/zomato_rec/app/ui.py` — Streamlit (recommended MVP) or Gradio app
- Preference form: location, budget, cuisine, min rating, additional preferences
- Results view: restaurant name, cuisine, rating, estimated cost, explanation, optional summary
- Indicators for `source` (LLM vs fallback) and `relaxed_filters` when true

### Tasks

1. **Form**
   - Structured controls for hard fields; textarea for soft preferences
   - Sensible defaults (`top_k=5`, mid rating, etc.)
   - Optional: dropdowns fed by loader meta (cities/cuisines) if cheap to compute
2. **Submit flow**
   - Call `recommend()` orchestrator; show spinner while waiting on LLM
   - Surface validation errors inline
3. **Results**
   - Ranked list/cards with required fields from the problem statement
   - Show “why recommended” from the LLM
   - Empty state with guidance to broaden location/cuisine/budget
4. **Run instructions**
   - Document `streamlit run ...` (full README polish can wait for P4)

### Acceptance criteria

- [ ] User can submit the full preference set from the problem statement
- [ ] Top recommendations display name, cuisine, rating, estimated cost
- [ ] Explanations (and summary if present) are visible
- [ ] App works when LLM is unavailable (fallback messaging)

### Exit demo

Local Streamlit session: enter Bangalore + medium + Italian + rating ≥ 4 → see ranked recommendations.

---

## Phase 4 — Hardening, Tests & Documentation

### Objective

Make the project reproducible for others: tests without live HF/LLM, solid config, README, and optional FastAPI surface sharing the same orchestrator.

```mermaid
flowchart LR
    Fixtures["tests/fixtures restaurant sample"] --> FilterT["test_filter.py"]
    Fixtures --> ParserT["test_parser.py"]
    MockLLM["Mocked LLM client"] --> RecT["test_recommend_fallback.py"]
    FilterT --> Pytest["pytest offline"]
    ParserT --> Pytest
    RecT --> Pytest
    Readme["README + .env.example"] --> Demo["Clean-venv demo"]
    FastAPI["Optional POST /recommend"] --> Orch["Same recommend() orchestrator"]
```

### Deliverables

- `tests/test_filter.py`, `tests/test_parser.py`, `tests/test_recommend_fallback.py`
- Small fixture CSV/Parquet for CI
- Completed `.env.example`, `README.md` (setup, ingest, run UI, env vars)
- Resilience polish (timeouts, clearer errors)
- Optional: `src/zomato_rec/app/api.py` with `POST /recommend`, `GET /health`

### Tasks

1. **Unit tests**
   - Filter: match, no-match, relax path
   - Parser: valid JSON, bad JSON, unknown ids
   - Orchestrator: mocked LLM success + failure → fallback
2. **Config & safety**
   - Confirm secrets only via env
   - Truncate/sanitize free-text preference length
   - Reasonable LLM timeout and error messages in UI
3. **README**
   - Problem one-liner + architecture pointer
   - Setup: venv, install, ingest, `.env`, run Streamlit
   - Phase status / how to demo
4. **Optional API**
   - FastAPI routes wrapping the same `recommend()` service
   - Contract aligned with architecture §9
5. **Nice-to-have**
   - `GET /meta` for UI dropdowns
   - Basic logging of prompt version + `source` (avoid logging full prompts with sensitive text)

### Acceptance criteria

- [ ] `pytest` passes offline (no HF download, no real LLM key required)
- [ ] New contributor can ingest + run UI from README alone
- [ ] Fallback and validation behaviors are covered by tests
- [ ] (If API added) `POST /recommend` matches the Pydantic response model

### Exit demo

`pytest` green + README walkthrough on a clean machine/venv.

---

## Cross-Cutting Conventions (All Phases)

| Topic | Rule |
|-------|------|
| Package layout | Keep business logic in `data/`, `llm/`, `services/`; UI/API stay thin |
| Data | Never call Hugging Face inside the request path—only read `data/processed/` |
| LLM | Never send the full dataset; cap candidates |
| Models | Share Pydantic models across filter, LLM, UI, API |
| Secrets | `.env` local only; commit `.env.example` |
| Scope | No accounts, booking, or fine-tuning in P0–P4 |

---

## Suggested Timeline (Indicative)

| Phase | Effort (solo, part-time) |
|-------|---------------------------|
| P0 | 0.5–1 day |
| P1 | 0.5–1 day |
| P2 | 1–2 days |
| P3 | 0.5–1 day |
| P4 | 1 day |

Adjust for first-time Hugging Face / LLM setup. Do not start P3 until P2’s orchestrator works from a script.

---

## Definition of Done (Whole Project)

```mermaid
flowchart LR
    Data["Local HF restaurant store"] --> Filter["Preference-driven filter"]
    Filter --> Rank["LLM rank + explanations or fallback"]
    Rank --> UI["UI shows name, cuisine, rating, cost"]
    UI --> Ship["Tests and README reproduce the demo"]
```

The project is done when all of the following are true:

1. Real HF Zomato data is ingested and queryable locally  
2. User preferences drive structured filtering  
3. LLM ranks candidates and explains fits (with safe fallback)  
4. UI shows name, cuisine, rating, estimated cost (+ explanations)  
5. Tests and README make the demo reproducible  

That fully satisfies [ProblemStatement.md](./ProblemStatement.md) under the design in [architecture.md](./architecture.md).

---

## Phase Checklist (Quick Tracker)

- [x] **P0** Bootstrap + ingest → processed restaurants  
- [x] **P1** Preferences + filter → candidate list  
- [x] **P2** LLM client + prompts + parser + orchestrator (Groq)  
- [x] **P3** Streamlit UI → end-to-end demo  
- [x] **P4** Tests + README (+ optional FastAPI)  
