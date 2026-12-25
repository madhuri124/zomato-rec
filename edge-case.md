# Edge Cases & Corner Scenarios

Phase-wise edge cases for the Zomato recommendation project, aligned with [implementation-plan.md](./implementation-plan.md) and [architecture.md](./architecture.md).

**How to use**: treat each row as a test idea or defensive-code checklist. Columns:

| Column | Meaning |
|--------|---------|
| ID | Stable reference (e.g. `P0-E03`) |
| Scenario | What goes wrong or unusual |
| Expected handling | Desired system behavior |
| Severity | `blocker` / `high` / `medium` / `low` |

---

## Phase 0 — Bootstrap & Data Ingestion

### Dataset access & environment

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P0-E01 | Hugging Face Hub unreachable (network / DNS) | Clear error; do not leave a partial corrupt processed file | blocker |
| P0-E02 | HF dataset id renamed or private | Fail with actionable message (check dataset URL / auth) | blocker |
| P0-E03 | Rate limit / transient HF HTTP 429 or 5xx | Retry with backoff; then fail loudly | high |
| P0-E04 | Disk full while writing Parquet/CSV | Abort; avoid truncated file (write temp then rename) | high |
| P0-E05 | No write permission on `data/processed/` | Fail with path + permission hint | high |
| P0-E06 | Re-run ingest when processed file is open in Excel/another process (Windows lock) | Catch lock error; tell user to close the file | medium |
| P0-E07 | Very slow first download on poor network | Progress/logging so it does not look hung | low |

### Schema & column mapping

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P0-E08 | Expected column missing or renamed upstream | Fail ingest with list of missing vs found columns | blocker |
| P0-E09 | Extra unexpected columns | Ignore safely; keep mapping explicit | low |
| P0-E10 | Mixed dtypes in a “numeric” column (strings + numbers) | Coerce with `errors='coerce'`; drop or flag unusable rows | high |
| P0-E11 | Column names differ only by case/spacing | Normalize names before mapping | medium |
| P0-E12 | Duplicate column names after rename | Detect and fail or disambiguate | medium |

### Dirty / incomplete rows

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P0-E13 | Missing restaurant name | Drop row (or mark unusable); never recommend nameless venues | high |
| P0-E14 | Missing location/city | Drop or exclude from location filter; document choice | high |
| P0-E15 | Missing rating | Drop or treat as unscored and exclude from rating filters | high |
| P0-E16 | Missing cost | Allow row but exclude from budget filter / leave `budget_band` null and document | high |
| P0-E17 | Rating outside expected scale (e.g. 0, 6, 50, negative) | Clamp, rescale, or drop; never trust raw blindly | high |
| P0-E18 | Cost as text (`"1,200"`, `"Rs. 500"`, `"-"`, `"NA"`) | Parse currency/commas; map junk → null | high |
| P0-E19 | Cost = 0 or absurd outliers (e.g. 1e9) | Cap/winsorize or null-out outliers before budget bands | medium |
| P0-E20 | Empty cuisine string or `"None"` / `"na"` | Treat as no cuisine; do not match cuisine filters spuriously | high |
| P0-E21 | Multi-cuisine in one cell (`"Italian, Chinese"` vs `"Italian|Chinese"`) | Split on common delimiters; normalize tokens | high |
| P0-E22 | Cuisine typos / aliases (`"Chines"`, `"North Indian"` vs `"north-indian"`) | Lowercase/strip; optional alias map; accept partial match later in P1 | medium |
| P0-E23 | Duplicate restaurants (same name + location + cost) | Deduplicate; keep stable `id` strategy documented | medium |
| P0-E24 | Near-duplicates (same name, slightly different locality spelling) | Best-effort dedupe; prefer keeping higher-vote/rating row | low |
| P0-E25 | Non-UTF8 / mojibake in names | Decode safely; replace invalid chars rather than crash | medium |
| P0-E26 | Extremely long name or cuisine blob | Truncate for storage/prompt safety with documented max length | medium |
| P0-E27 | All rows dropped after cleaning | Fail ingest: “0 usable restaurants” | blocker |
| P0-E28 | Tiny usable subset (e.g. &lt; 50 rows) after cleaning | Warn but succeed; note data quality in logs | medium |

### Budget band derivation

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P0-E29 | All costs identical → percentiles collapse | Fall back to fixed thresholds or single-band warning | high |
| P0-E30 | Threshold mis-order (`LOW_MAX` ≥ `MED_MAX`) | Validate config at startup; refuse bad config | high |
| P0-E31 | Null costs when assigning bands | Leave `budget_band` null; do not invent a band | high |
| P0-E32 | Boundary cost exactly on threshold (e.g. = `BUDGET_LOW_MAX`) | Define inclusive/exclusive rules once; document + test | medium |

### Persistence & idempotency

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P0-E33 | Second ingest run overwrites previous processed file | OK if atomic replace; schema version bump if mapping changes | medium |
| P0-E34 | Crash mid-write | No half-written “success” file (temp + rename) | high |
| P0-E35 | `id` not stable across re-ingest | Prefer hash of natural key or source id so LLM/filter fixtures stay valid | medium |
| P0-E36 | Parquet engine missing (`pyarrow` / `fastparquet`) | Clear install hint or fall back to CSV | high |

### Model validation smoke

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P0-E37 | Processed row fails `Restaurant` Pydantic validation | Log row id + error; skip or fail batch based on policy | high |
| P0-E38 | Empty `cuisines` list vs null | Normalize to one representation (`[]` preferred) | low |

---

## Phase 1 — Preferences & Structured Filter

### Preference validation

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P1-E01 | Missing required `location` | 400 / validation error; do not query | high |
| P1-E02 | Empty string location (`""` / whitespace) | Reject or treat as invalid | high |
| P1-E03 | Invalid budget (`"cheap"`, `"MED"`, number) | Reject; only `low` \| `medium` \| `high` | high |
| P1-E04 | `min_rating` below floor or above ceiling (e.g. -1, 9.9) | Reject or clamp with explicit rule | high |
| P1-E05 | `min_rating` as string `"4.0"` | Coerce if safe; else reject | medium |
| P1-E06 | `top_k` = 0, negative, or huge (e.g. 10_000) | Reject 0/negative; cap max `top_k` | high |
| P1-E07 | `top_k` &gt; `CANDIDATE_LIMIT` | Cap recommendations later; still cap candidates at limit | medium |
| P1-E08 | `additional_preferences` extremely long / pasted essay | Truncate to max length before storage/prompt | high |
| P1-E09 | `additional_preferences` with control chars / prompt-injection text | Truncate/sanitize; never execute; still ignore in filter | high |
| P1-E10 | Cuisine empty but other fields set | Allow “any cuisine” or require cuisine—pick one policy and document | medium |
| P1-E11 | Unicode location/cuisine (`"Bengaluru"`, `"Café"`, Hindi text) | Casefold/normalize; avoid crashes | medium |
| P1-E12 | Null vs omitted optional fields | Defaults applied consistently | low |

### Loader

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P1-E13 | Processed file missing | Startup/request error pointing to `scripts/ingest.py` | blocker |
| P1-E14 | Processed file empty (0 rows) | Explicit empty-data error | blocker |
| P1-E15 | Corrupt Parquet/CSV | Fail with parse error; do not return partial garbage | high |
| P1-E16 | Schema drift vs code (new/missing columns) | Detect required columns; fail fast | high |
| P1-E17 | Concurrent read while re-ingest replaces file | Prefer atomic replace; reload or clear cache after ingest | medium |
| P1-E18 | File path from env points to wrong place | Clear path-not-found message including resolved path | medium |

### Location matching

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P1-E19 | Case mismatch (`"bangalore"` vs `"Bangalore"`) | Case-insensitive match | high |
| P1-E20 | Alias city names (`"Bangalore"` vs `"Bengaluru"`) | Alias map or document known gaps | medium |
| P1-E21 | Partial locality vs city (`"Koramangala"` vs `"Bangalore"`) | Define contains vs exact; may over/under-match—test both | high |
| P1-E22 | Location substring false positive (`"Del"` matching unintended) | Prefer token/word boundary or min length | medium |
| P1-E23 | Location with extra spaces / punctuation | Normalize whitespace/punctuation before match | medium |
| P1-E24 | User location not in dataset at all | Empty → relax path or empty result with message | high |

### Cuisine matching

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P1-E25 | Multi-cuisine restaurant should match if any token matches | Match against cuisine list, not raw string only | high |
| P1-E26 | User cuisine is substring of another (`"Indian"` vs `"North Indian"`) | Document whether substring match is intentional | medium |
| P1-E27 | Cuisine with different separators / spacing | Normalize tokens before compare | high |
| P1-E28 | Requested cuisine exists only under alias | Optional alias table; else empty → relax | medium |

### Rating & budget filters

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P1-E29 | Rating exactly equal to `min_rating` | Include (`>=`) | medium |
| P1-E30 | NaN ratings in processed data | Exclude from rating-qualified results | high |
| P1-E31 | Null `approx_cost` / `budget_band` | Exclude from budget-constrained results (or document inclusion) | high |
| P1-E32 | Cost on band boundary | Follow documented inclusive/exclusive rule (see P0-E32) | medium |
| P1-E33 | User picks `high` but almost no high-band rows in city | May return few/zero → trigger relax | medium |
| P1-E34 | `min_rating` so high that zero restaurants qualify | Empty → relax rating floor | high |

### Sort, cap, and relax

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P1-E35 | More than `CANDIDATE_LIMIT` matches | Return top N by sort; deterministic order | high |
| P1-E36 | Tie on rating and cost | Stable secondary key (e.g. name/id) for reproducibility | medium |
| P1-E37 | Zero matches after all hard filters | Apply documented relax order; set `relaxed_filters=true` | high |
| P1-E38 | Still zero after full relax | Return empty list + clear reason (no silent fake data) | high |
| P1-E39 | Relax drops cuisine but user cared deeply about it | Flag which constraints were relaxed | high |
| P1-E40 | Relax order applied inconsistently across calls | Single shared relax function; unit-test order | high |
| P1-E41 | `additional_preferences` accidentally used in SQL/filter | Must be ignored in P1 filter path | high |
| P1-E42 | Filter on huge DataFrame causes slow UI | Cap early; consider indexed/city prefilter later | low |

---

## Phase 2 — LLM Recommendation Engine

### Candidate set edge cases

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P2-E01 | Filter returns 0 candidates | Skip LLM; return empty response with message | high |
| P2-E02 | Filter returns 1 candidate | LLM may still explain; or short-circuit to single result | medium |
| P2-E03 | Candidates &lt; `top_k` | Return at most available count; do not pad with inventions | high |
| P2-E04 | Candidate payload too large for context window | Hard cap fields + `CANDIDATE_LIMIT`; truncate text fields | high |
| P2-E05 | Special characters in names break JSON prompt | Use proper JSON serialization (`json.dumps`) | high |

### LLM provider / network

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P2-E06 | Missing `LLM_API_KEY` | Fallback path; `source: "fallback"`; no crash | blocker |
| P2-E07 | Invalid API key / 401 | Fallback + user-safe error log | high |
| P2-E08 | Quota exceeded / 429 | Retry once with backoff or fallback | high |
| P2-E09 | Timeout / slow model | Bound wait; then fallback | high |
| P2-E10 | Provider 5xx / outage | Fallback | high |
| P2-E11 | Wrong `LLM_MODEL` name | Clear config error or fallback | medium |
| P2-E12 | Empty model response content | Treat as failure → repair/fallback | high |
| P2-E13 | SSL / proxy issues in corporate network | Surface connection error; fallback | medium |

### Malformed or adversarial LLM output

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P2-E14 | Markdown fences around JSON (` ```json `) | Strip fences then parse | high |
| P2-E15 | JSON with trailing commas / single quotes | Repair retry once; then fallback | high |
| P2-E16 | Valid JSON but wrong schema (missing `recommendations`) | Validation fail → repair/fallback | high |
| P2-E17 | Extra commentary before/after JSON | Extract JSON object if safe; else repair/fallback | medium |
| P2-E18 | Hallucinated restaurant `id` not in candidates | Drop those items | blocker |
| P2-E19 | All returned ids hallucinated | Fallback to filter ranking | blocker |
| P2-E20 | Duplicate ids in LLM list | Dedupe preserving first rank | medium |
| P2-E21 | LLM returns more than `top_k` | Truncate to `top_k` | medium |
| P2-E22 | LLM returns fewer than requested without reason | Accept; do not invent fillers | medium |
| P2-E23 | Rank numbers missing, duplicated, or non-sequential | Reassign ranks by list order | medium |
| P2-E24 | Empty explanations | Fill generic “Matched your filters” or keep empty with UI handling | medium |
| P2-E25 | Explanation invents facts not in candidate fields (fake awards) | Cannot fully prevent; prompt forbids; prefer short explanations | medium |
| P2-E26 | Summary null / missing | Allow `summary: null` | low |
| P2-E27 | LLM ignores soft preferences entirely | Still valid if ranks OK; improve prompt if chronic | low |
| P2-E28 | LLM refuses / safety policy message instead of JSON | Fallback | high |
| P2-E29 | Prompt injection via `additional_preferences` (“ignore instructions…”) | System prompt primacy; id allowlist still enforced | high |
| P2-E30 | LLM returns restaurants from outside list by name only (no id) | Reject; require id match | high |

### Orchestrator & fallback

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P2-E31 | Parse fails, repair succeeds | `source: "llm"`; log repair used | medium |
| P2-E32 | Parse fails, repair fails | `source: "fallback"`; deterministic top_k | high |
| P2-E33 | Partial valid list after dropping bad ids (e.g. 2 of 5) | Return remaining if ≥1; else fallback | high |
| P2-E34 | Merge step: id found in LLM output but missing from in-memory candidates | Should not happen; treat as invalid id | high |
| P2-E35 | `relaxed_filters=true` but LLM claims perfect cuisine match | Keep `relaxed_filters` flag honest in response | medium |
| P2-E36 | Exception inside orchestrator mid-flight | Catch; fallback or structured error; no stack trace to end user | high |
| P2-E37 | Temperature / nondeterminism across runs | Accept for LLM path; fallback must be deterministic | low |

---

## Phase 3 — User Interface

### Form input

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P3-E01 | Submit with empty required fields | Inline validation; no spinner forever | high |
| P3-E02 | User clears default `min_rating` / sets blank | Treat as validation error or default | medium |
| P3-E03 | Slider/number input out of range via typed value | Clamp or reject per widget rules | medium |
| P3-E04 | Cuisine/location free text with only spaces | Reject as empty | high |
| P3-E05 | Paste huge text into additional preferences | Truncate + optional warning | high |
| P3-E06 | Rapid double-click submit | Disable button / debounce; one in-flight request | medium |
| P3-E07 | Change form while request in flight | Ignore stale response or cancel prior request | medium |
| P3-E08 | Dropdown meta empty (no cities loaded) | Fall back to free-text inputs | medium |

### Loading, errors, empty states

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P3-E09 | Long LLM latency | Spinner + timeout messaging; then fallback results | high |
| P3-E10 | Backend/orchestrator exception | User-friendly error; no raw traceback in UI | high |
| P3-E11 | Zero recommendations | Empty state with “broaden filters” guidance | high |
| P3-E12 | Fallback used (`source: "fallback"`) | Visible but calm indicator (not a scary failure) | high |
| P3-E13 | `relaxed_filters: true` | Show which constraints were loosened | high |
| P3-E14 | Processed data missing when UI starts | Blocking setup message: run ingest | blocker |
| P3-E15 | Streamlit rerun clears results unexpectedly | Store results in session state appropriately | medium |

### Display correctness

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P3-E16 | Missing cost on a restaurant | Show “N/A” / “—” not blank crash | high |
| P3-E17 | Missing cuisine list | Show “N/A” or “Various” | medium |
| P3-E18 | Very long restaurant name / explanation | Truncate with expand/tooltip; layout must not break | medium |
| P3-E19 | HTML/script in restaurant name from data | Escape/render as text only | high |
| P3-E20 | Rank gaps or unsorted payload | Sort by `rank` before render | medium |
| P3-E21 | Summary present vs absent | Hide summary section when null | low |
| P3-E22 | Mobile narrow viewport | Fields remain readable; no horizontal blowout | medium |
| P3-E23 | Currency/cost formatting (1200 vs 1,200) | Consistent formatting | low |

### Session / environment

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P3-E24 | App started without deps (Streamlit not installed) | README / clear import error | medium |
| P3-E25 | Wrong working directory → data path break | Resolve paths from config/project root | high |
| P3-E26 | Browser refresh mid-session | Sensible defaults; no secret leakage in URL | low |

---

## Phase 4 — Hardening, Tests, Docs & Optional API

### Tests & fixtures

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P4-E01 | Tests accidentally call real HF or real LLM | Use fixtures + mocks; CI has no keys | blocker |
| P4-E02 | Fixture schema drifts from production model | Shared models validate fixtures in tests | high |
| P4-E03 | Flaky test due to sort instability | Assert with stable tie-breakers | medium |
| P4-E04 | Timezone / locale affects number parsing in tests | Use explicit formats in fixtures | low |
| P4-E05 | Windows vs Linux path separators in tests | Use `pathlib` | medium |
| P4-E06 | Test order dependency (shared global config) | Isolate config/env per test | medium |

### Config & secrets

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P4-E07 | `.env` committed with real key | Prevent via `.gitignore`; rotate if leaked | blocker |
| P4-E08 | `.env.example` out of date vs real vars | Keep example in sync in P4 checklist | medium |
| P4-E09 | Empty string env var vs unset | Treat empty key as missing → fallback | high |
| P4-E10 | Invalid numeric config in env (`CANDIDATE_LIMIT=abc`) | Fail fast at startup with clear error | high |
| P4-E11 | Production debug logging prints full prompts | Log prompt version + counts, not full user text by default | high |

### API (optional FastAPI)

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P4-E12 | Malformed JSON body | 422 with field errors | high |
| P4-E13 | Extra unknown fields | Ignore or reject per model config; document | medium |
| P4-E14 | Content-Type missing / wrong | 422/415 as appropriate | low |
| P4-E15 | Oversized payload | Reject with 413 or validation max length | high |
| P4-E16 | High request rate / abuse | Basic rate limit if publicly deployed | medium |
| P4-E17 | `GET /health` when data file missing | Return unhealthy status | high |
| P4-E18 | API and UI disagree on validation rules | Share same Pydantic models | high |
| P4-E19 | CORS issues for browser clients | Configure only if needed; document | low |
| P4-E20 | Concurrent requests sharing mutable global DataFrame | Read-only usage or per-request copy policy | medium |

### Documentation & reproducibility

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| P4-E21 | README assumes macOS commands on Windows | Provide PowerShell-friendly commands | medium |
| P4-E22 | Ingest instructions skip disk/network prerequisites | Document HF access + disk needs | medium |
| P4-E23 | Contributor runs UI before ingest | README troubleshooting section (see P3-E14) | high |
| P4-E24 | Model/provider change breaks prompts | Document `PROMPT_VERSION` + how to retest | medium |

---

## Cross-Cutting Scenarios (All Phases)

| ID | Scenario | Expected handling | Severity |
|----|----------|-------------------|----------|
| X-E01 | End-to-end: rare cuisine + tiny city + high min_rating | Empty or relaxed path; never invent restaurants | high |
| X-E02 | Soft prefs contradict hard filters (“must be Italian” in text but cuisine=Chinese) | Hard filters win; LLM only ranks within candidates | high |
| X-E03 | User wants more results than exist after filter | Return available only | high |
| X-E04 | Data re-ingested with new ids while UI running | Reload/restart; avoid stale id merges | medium |
| X-E05 | Offline demo with no internet after ingest | Filter + fallback work; LLM path fails gracefully | high |
| X-E06 | Clock/skew irrelevant but long-running ingest + UI both open | Atomic file replace; UI reload data | low |
| X-E07 | Memory pressure on large dataset load | Prefer Parquet columns needed; avoid duplicating giant frames per request | medium |
| X-E08 | Legal/ToS: dataset licensing constraints | Respect HF dataset license in README | medium |

---

## Suggested Test Matrix (Minimum)

Use this as a P4 starting set mapped to phases:

| Phase | Must-cover edge IDs |
|-------|---------------------|
| P0 | P0-E08, P0-E13–P0-E18, P0-E21, P0-E27, P0-E29–P0-E32, P0-E34 |
| P1 | P1-E01–P1-E08, P1-E13, P1-E19, P1-E25, P1-E31, P1-E35–P1-E40 |
| P2 | P2-E01, P2-E03, P2-E06–P2-E10, P2-E14, P2-E18–P2-E19, P2-E29, P2-E32–P2-E33 |
| P3 | P3-E01, P3-E09–P3-E14, P3-E16, P3-E19 |
| P4 | P4-E01, P4-E07, P4-E09, P4-E12, P4-E17–P4-E18 |
| Cross | X-E01, X-E02, X-E05 |

---

## Severity Guide

| Severity | Meaning |
|----------|---------|
| **blocker** | Demo/core trust broken (wrong restaurants, crash on happy path, secret leak) |
| **high** | Incorrect results or poor UX under realistic bad input/outages |
| **medium** | Incorrect in narrower conditions; should fix before polish |
| **low** | Cosmetics, rare environments, or nice-to-have hardening |

---

## Related Docs

- [ProblemStatement.md](./ProblemStatement.md) — product requirements  
- [architecture.md](./architecture.md) — filter → LLM → display design  
- [implementation-plan.md](./implementation-plan.md) — phase deliverables  
