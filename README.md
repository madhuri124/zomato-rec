# Zomato Rec

AI-powered restaurant recommendation service (Zomato use case): filter a real restaurant dataset by user preferences, then use **Groq** to rank and explain suggestions.

Docs: [ProblemStatement.md](./ProblemStatement.md) · [architecture.md](./architecture.md) · [implementation-plan.md](./implementation-plan.md) · [edge-case.md](./edge-case.md)

## Quick start (Windows PowerShell)

```powershell
cd Zomato_1stproject
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev,api]"
copy .env.example .env
```

1. Set `GROQ_API_KEY` in `.env` ([Groq Console](https://console.groq.com/)).
2. Ingest data once:

```powershell
python scripts/ingest.py
```

3. Run the **basic web UI**:

```powershell
.\scripts\run_api.ps1
```

Open **http://127.0.0.1:8000/** — preference form + ranked restaurant results.

Optional Streamlit UI:

```powershell
streamlit run src/zomato_rec/app/ui.py
```

Or: `.\scripts\run_ui.ps1` → http://localhost:8501

## Environment variables

See [`.env.example`](./.env.example). Important keys:

| Variable | Purpose |
|----------|---------|
| `GROQ_API_KEY` | Groq API key (required for LLM ranking) |
| `LLM_MODEL` | Default `openai/gpt-oss-120b` |
| `LLM_PROVIDER` | Default `groq` |
| `BUDGET_LOW_MAX` / `BUDGET_MED_MAX` | Cost band cutoffs (INR for two) |
| `CANDIDATE_LIMIT` | Max restaurants sent to the LLM |
| `DATA_PATH` | Processed Parquet path |

Never commit `.env` (it is gitignored).

## CLI demos

```powershell
# Phase 1 — filter only
python scripts/filter_demo.py --location Bangalore --budget medium --cuisine Italian --min-rating 4.0

# Phase 2 — filter + Groq (falls back if no key)
python scripts/recommend_demo.py --location Bangalore --budget medium --cuisine Italian --min-rating 4.0
```

## Web UI + API (FastAPI)

```powershell
uvicorn zomato_rec.app.api:app --reload --app-dir src --host 127.0.0.1 --port 8000
```

| Method | Path | Description |
|--------|------|-------------|
| `GET`/`POST` | `/` | **Basic HTML UI** (form + recommendations) |
| `GET` | `/health` | Liveness + data/LLM status |
| `GET` | `/meta` | Sample locations/cuisines + budget thresholds |
| `POST` | `/recommend` | JSON API → `RecommendationResponse` |

Example:

```powershell
curl -X POST http://127.0.0.1:8000/recommend -H "Content-Type: application/json" -d "{\"location\":\"Bangalore\",\"budget\":\"medium\",\"cuisine\":\"Italian\",\"min_rating\":4.0,\"top_k\":5}"
```

## Tests (offline)

Uses `tests/fixtures/` only — no Hugging Face download and no live Groq key required.

```powershell
pytest -q
```

## Project layout

```text
src/zomato_rec/
  data/          # ingest, loader, filter
  llm/           # Groq client, prompts, parser
  services/      # recommend orchestrator
  app/ui.py      # Streamlit UI
  app/api.py     # Optional FastAPI
scripts/         # ingest / filter_demo / recommend_demo / run_ui
tests/           # unit + API tests + fixtures
data/processed/  # restaurants.parquet (after ingest)
```

## How it works

1. **Filter** hard constraints (location, cuisine, rating, budget)
2. **Groq LLM** ranks a small candidate set and explains fits
3. **Fallback** to filter ranking if the key/API/JSON fails
4. **UI/API** display name, cuisine, rating, estimated cost, explanations

## Project status

- [x] **P0** Bootstrap + data ingestion
- [x] **P1** Preferences + structured filter
- [x] **P2** LLM recommendation engine (Groq)
- [x] **P3** Streamlit UI
- [x] **P4** Tests, hardening, optional FastAPI
