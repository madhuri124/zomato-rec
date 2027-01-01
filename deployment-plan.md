# Deployment Plan

## Deploy Zomato Rec on Vercel

Phase-wise plan to host this project on [Vercel](https://vercel.com/docs/frameworks/backend/fastapi). Local setup stays in [README.md](./README.md). Architecture and request flow stay in [architecture.md](./architecture.md).

**Target surface:** the FastAPI app, which serves both the latest HTML/CSS/JS frontend and the JSON API from `src/zomato_rec/app/api.py`. Streamlit remains a local demo.

**Approach:** keep ingest offline, ship the processed Parquet file with the function, call Groq at request time, and fall back to filter ranking when the key or API fails.

---

## Overview

| Phase | Name | Goal | Depends on |
|-------|------|------|------------|
| **D0** | Fit check | Confirm local FastAPI UI/API and Vercel account | — |
| **D1** | Packaging review | Confirm entrypoint, deps, data file, and Vercel config | D0 |
| **D2** | Git + env | Commit deploy files, set Vercel environment variables | D1 |
| **D3** | Preview deploy | First Vercel URL, health + UI + API checks | D2 |
| **D4** | Production | Production env, domain, rollback, ops notes | D3 |

```mermaid
flowchart LR
    D0["D0 Fit check"] --> D1["D1 Packaging review"]
    D1 --> D2["D2 Git and env"]
    D2 --> D3["D3 Preview deploy"]
    D3 --> D4["D4 Production"]
```

**Out of scope:** Streamlit on Vercel, live Hugging Face ingest on each request, user accounts, booking APIs, vector search.

---

## Why FastAPI on Vercel

Vercel runs FastAPI as one Python Function. The current app already exposes the latest frontend and the API on the same origin:

| Method | Path | Role |
|--------|------|------|
| `GET` / `POST` | `/` | Latest preference form + ranked results |
| `GET` | `/static/*` | CSS, JS, GSAP, food images |
| `GET` | `/health` | Data file + LLM key status |
| `GET` | `/meta` | Locations, cuisines, budget cutoffs |
| `POST` | `/recommend` | JSON recommendations |

Streamlit is a poor Vercel fit: Vercel has no Streamlit preset, and Streamlit expects a long-lived server session. Keep `streamlit run src/zomato_rec/app/ui.py` for local use only.

```mermaid
flowchart TB
    subgraph Clients
        Browser["Browser"]
        Curl["API client"]
    end

    subgraph Vercel["Vercel project"]
        Fn["Python Function<br/>app.py → FastAPI"]
        Bundle["Bundled files<br/>Parquet · templates · static"]
    end

    subgraph External
        Groq["Groq API<br/>openai/gpt-oss-120b"]
    end

    Browser --> Fn
    Curl --> Fn
    Fn --> Bundle
    Fn --> Groq
    Fn --> Browser
    Fn --> Curl
```

---

## Current packaging

These files are already in the working tree from the earlier Vercel packaging work:

| Path | Role |
|------|------|
| `app.py` | Vercel entrypoint; re-exports FastAPI `app` |
| `.python-version` | Pins Python `3.12` |
| `pyproject.toml` | Runtime deps include FastAPI; `[tool.vercel] entrypoint = "app:app"` |
| `requirements.txt` | Runtime-only dependency list |
| `vercel.json` | `maxDuration` 60s; include Parquet/templates/static |
| `.vercelignore` | Skip local/dev-only trees |
| `.gitignore` | Allows `data/processed/restaurants.parquet`; ignores `.env` and `.vercel` |

Several of those files are still uncommitted. A Git-based Vercel deploy will not see them until they are committed and pushed.

```mermaid
flowchart TD
    Start["Ready to deploy?"] --> Entry{"app.py present?"}
    Entry -->|no| AddEntry["Add root app.py"]
    Entry -->|yes| Data{"restaurants.parquet committed?"}
    AddEntry --> Data
    Data -->|no| CommitData["Commit processed Parquet"]
    Data -->|yes| Env{"GROQ_API_KEY set in Vercel?"}
    CommitData --> Env
    Env -->|no| SetEnv["Add Preview and Production env vars"]
    Env -->|yes| Deploy["Deploy from repo root"]
    SetEnv --> Deploy
```

---

## Runtime topology

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant Vercel as Vercel Function
    participant Store as restaurants.parquet
    participant Groq as Groq LLM

    User->>Vercel: GET /
    Vercel->>Store: load restaurants
    Store-->>Vercel: rows
    Vercel-->>User: latest HTML UI

    User->>Vercel: POST / preferences
    Vercel->>Store: filter candidates
    alt GROQ_API_KEY set
        Vercel->>Groq: rank and explain
        Groq-->>Vercel: JSON or error
    else Missing key or Groq error
        Note over Vercel: fallback ranking by rating and cost
    end
    Vercel-->>User: HTML cards or JSON
```

Request path rules:

- Never call Hugging Face inside a Vercel request.
- Read `data/processed/restaurants.parquet` from the function bundle.
- Keep `LLM_TIMEOUT_SECONDS` below the function `maxDuration`.
- Serve `/static/*` from the FastAPI `StaticFiles` mount. Those images (~9 MB) must stay in the bundle.

---

## Phase D0 — Fit check

### Objective

Confirm the local app and Vercel access before the first deploy.

### Tasks

1. Confirm local FastAPI still works:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev,ingest,ui,api]"
uvicorn app:app --host 127.0.0.1 --port 8000
```

2. Check `GET http://127.0.0.1:8000/health` returns `data_file_present: true`.
3. Submit Bangalore + medium + Italian on the latest UI.
4. Create or sign in to a Vercel account.
5. Confirm the GitHub repo `madhuri124/zomato-rec` can be imported, or plan a CLI deploy.

### Acceptance criteria

- [ ] Local `/`, `/health`, and `/recommend` work with the processed Parquet file
- [ ] Latest frontend assets load from `/static/`
- [ ] Vercel account is available
- [ ] Streamlit is documented as local-only for this plan

---

## Phase D1 — Packaging review

### Objective

Confirm the repo already looks like a Vercel FastAPI project. Fix only what is still missing.

### Checklist

- [ ] Root `app.py` exposes `app`
- [ ] `.python-version` is `3.12`
- [ ] Runtime dependencies include FastAPI, Jinja2, python-multipart, pandas, pyarrow, openai
- [ ] `datasets` and `streamlit` stay out of the Vercel runtime install
- [ ] `vercel.json` keys the function on `app.py`
- [ ] `includeFiles` keeps `data/processed/**`, templates, and static files
- [ ] `.vercelignore` does not exclude `src/`, `data/processed/`, or `app.py`
- [ ] `restaurants.parquet` exists locally (~310 KB)

### Local import check

```powershell
python -c "from app import app; print(app.title)"
```

Expected: `Zomato Rec`

### Bundle budget

Python Functions have a 500 MB uncompressed limit. This project should stay well under that.

| Item | Approx size |
|------|-------------|
| `restaurants.parquet` | 0.3 MB |
| UI static images + JS/CSS | ~9 MB |
| pandas + pyarrow + FastAPI stack | tens of MB |

If the build reports a size error, set `VERCEL_ANALYZE_BUILD_OUTPUT=1` and inspect the largest files.

### Acceptance criteria

- [ ] Entrypoint import works from the repo root
- [ ] Runtime dependency list has FastAPI and no Streamlit/datasets
- [ ] Parquet and static UI files are present for the bundle

---

## Phase D2 — Git and environment

### Objective

Get deploy files onto the remote and inject secrets in Vercel, not in Git.

### Tasks

1. Commit and push the Vercel packaging files and `data/processed/restaurants.parquet`.
2. Do **not** commit `.env`, `.env.local`, or `data/raw/`.
3. Create or link the Vercel project with Root Directory = repo root.
4. Set Framework Preset to FastAPI if it is not detected.
5. Add environment variables for **Preview** and **Production** before the first deploy. The first deploy of a new Vercel project goes to production.

### Environment variables

Set these in Vercel Project Settings → Environment Variables. Never commit real values.

| Variable | Required | Suggested value |
|----------|----------|-----------------|
| `GROQ_API_KEY` | Yes for LLM ranking | Secret from [Groq Console](https://console.groq.com/) |
| `LLM_PROVIDER` | Yes | `groq` |
| `LLM_MODEL` | Yes | `openai/gpt-oss-120b` |
| `LLM_TEMPERATURE` | No | `0.3` |
| `LLM_TIMEOUT_SECONDS` | No | `45` |
| `CANDIDATE_LIMIT` | No | `25` |
| `DEFAULT_TOP_K` | No | `5` |
| `BUDGET_LOW_MAX` | No | `500` |
| `BUDGET_MED_MAX` | No | `1000` |
| `DATA_PATH` | No | Leave unset to use `data/processed/restaurants.parquet` |
| `MAX_ADDITIONAL_PREFS_LEN` | No | `500` |

If `GROQ_API_KEY` is missing, the app should still return fallback rankings and show the existing “Groq is not configured” notice.

### Acceptance criteria

- [ ] Deploy files and Parquet are on the Git remote
- [ ] Preview and Production env vars are defined
- [ ] `.env` remains gitignored

---

## Phase D3 — Preview deploy

### Objective

Ship a Preview URL and prove the same flows that work locally.

### Tasks

1. Install Vercel CLI 48.1.8 or later, then from the repo root:

```powershell
npx vercel@latest login
npx vercel@latest link
npx vercel@latest env pull
npx vercel@latest dev
```

2. Local `vercel dev` checks:

- `GET /health` → `status: ok`, `data_file_present: true`
- `GET /` → latest form renders, restaurant count visible
- `POST /recommend` with Bangalore / medium / Italian
- Static CSS/JS/images load from `/static/...`

3. Create a Preview deployment:

```powershell
npx vercel@latest deploy
```

Or import the GitHub repo in the Vercel dashboard and deploy a non-production branch.

4. Repeat the same checks on the Preview URL.

5. Confirm fallback: omit the Groq key on a Preview env, redeploy, and verify `source=fallback` still returns restaurants.

```mermaid
flowchart TD
    Local["Local FastAPI smoke"] --> Dev["vercel dev"]
    Dev --> Preview["vercel deploy Preview"]
    Preview --> Health["GET /health"]
    Health --> UI["Latest UI search flow"]
    UI --> API["POST /recommend"]
    API --> Fallback["Missing-key fallback"]
    Fallback --> Ready["Preview accepted"]
```

### Acceptance criteria

- [ ] Preview `/health` is 200 with data present
- [ ] Latest UI returns ranked restaurants with name, cuisine, rating, cost
- [ ] `/recommend` JSON matches `RecommendationResponse`
- [ ] Missing Groq key still returns fallback results
- [ ] Build logs show the FastAPI preset and Python 3.12

### Exit demo

Open the Preview URL, search Bangalore + Italian, and confirm cards plus explanations or fallback copy.

---

## Phase D4 — Production

### Objective

Promote a tested Preview build, keep secrets out of Git, and leave a rollback path.

### Tasks

1. Confirm Production env vars, including `GROQ_API_KEY`.
2. After Preview is green, deploy Production:

```powershell
npx vercel@latest deploy --prod
```

Or merge to the production Git branch if the project is Git-connected.

3. Recheck `/health`, `/`, `/recommend` on the production URL.
4. Optional: add a custom domain in the Vercel dashboard.
5. Record the production URL in [README.md](./README.md).

### Rollback

- Vercel keeps prior deployments. Promote the last good deployment from the dashboard if a release fails.
- If `/health` returns 503, the Parquet file is missing from the bundle. Restore the tracked data file and redeploy.
- If ranking always falls back, check `GROQ_API_KEY` on that environment and Groq status.

### Ops notes

| Topic | Rule |
|-------|------|
| Secrets | Dashboard / CLI only; never commit `.env` |
| Data refresh | Re-run `python scripts/ingest.py` locally, commit the new Parquet, redeploy |
| Logs | Use Vercel runtime logs; do not log full prompts or API keys |
| Cold start | First request after idle may be slower while pandas loads Parquet |
| Region | Default `iad1`; change only if latency to Groq or users requires it |
| Rate limits | Public `/recommend` can be abused; add Vercel firewall or app-level limits if traffic grows |

### Acceptance criteria

- [ ] Production URL serves the latest UI over HTTPS
- [ ] `/health` reports data present and whether the LLM key is configured
- [ ] LLM path works with the Production Groq key
- [ ] README lists the live URL and the local Streamlit fallback

---

## Suggested timeline

| Phase | Effort (solo) |
|-------|----------------|
| D0 | 30–45 min |
| D1 | 15–30 min |
| D2 | 30–45 min |
| D3 | 1 hour |
| D4 | 30 min |

Most of the remaining time is Git push, env setup, and the first Vercel build. Packaging is already in the working tree.

---

## Definition of done

The Vercel deploy is done when all of the following are true:

1. Production URL loads the latest FastAPI UI
2. Processed restaurant data is served from the deployed bundle
3. Preferences return ranked restaurants with name, cuisine, rating, and cost
4. Groq ranking works when `GROQ_API_KEY` is set
5. Fallback ranking works when Groq is unavailable
6. `.env` and raw Hugging Face dumps stay out of Git

```mermaid
flowchart LR
    Pack["Packaged FastAPI app"] --> Preview["Preview URL verified"]
    Preview --> Prod["Production HTTPS UI"]
    Prod --> Health["/health data ok"]
    Health --> Recs["Search returns ranked restaurants"]
```

---

## Phase checklist

- [ ] **D0** Local FastAPI baseline + Vercel account
- [ ] **D1** Entrypoint, Python 3.12, runtime deps, Parquet present
- [ ] **D2** Commit/push deploy files + Vercel env vars
- [ ] **D3** Preview deploy verified
- [ ] **D4** Production deploy + README URL
