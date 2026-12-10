# HengSeng Sentiment Price Prediction Agent

This project forecasts the next trading session's closing price for five HKEX stocks and five KRX stocks. Phase 5 evaluates price-based forecasts and retains the prior-close baseline if validation favors it. Sentiment collection remains separate until time-aligned data support evaluation. Two compliant social sources per exchange remain unresolved.

## Local setup

Use Python 3.11. From the project root in PowerShell, run the following to reproduce the local environment and install dependencies when needed.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Use `.env.example` as the template for a local `.env`. The environment checker also accepts credentials from the process environment or an external file via `--env-file`. Process environment values take precedence. The requirements pin the tested Windows Python 3.11 environment.

```powershell
.\.venv\Scripts\python.exe scripts/check_environment.py --online
```

The checker prints import status, variable presence, and optional HTTPS reachability. After the supervisor configures fresh credentials, `--verify-credentials` adds read-only Apify account and Gemini model metadata checks. Exa is limited to HTTPS reachability in this checker. See [source feasibility](reports/source_feasibility.md) for provider findings.

## Phase 2B ingestion

```powershell
.\.venv\Scripts\python.exe -m src.ingestion.price_ingestion
.\.venv\Scripts\python.exe -m src.ingestion.news_ingestion --ticker 0700.HK --limit 1
.\.venv\Scripts\python.exe -m pytest -q
```

- Price ingestion requests 12 calendar months of daily OHLCV by default and writes one completed-session CSV per ticker under `data/raw/prices/`. A row must be a scheduled HKEX or KRX session and its original request must have started after the session close and after local midnight at the end of that trading date. This conservative delay keeps the closing auction and provisional same-day bars out of CSVs. The CLI can still show the latest available provider close separately. Use repeatable `--ticker` flags to limit scope and `--months` to request at least six months. Rows without closes are dropped and other missing values are preserved. The UTC bar timestamp is the provider's daily label, and the recorded retrieval timestamp represents the request start. [HKEX auction hours](https://www.hkex.com.hk/Global/Exchange/FAQ/Securities-Market/Trading?sc_lang=en)
- News ingestion reads `EXA_API_KEY` from `.env` and requires one ticker per invocation. A cache miss makes one metered Exa search. Change the result cap with `--limit` and the cache TTL with `--cache-hours` (default 6, 0 refreshes). CSVs in `data/raw/news/` contain headlines, available article text, source URLs, and UTC publication and retrieval timestamps. Undated, timezone-ambiguous, out-of-window, and duplicate-URL results are excluded.

## Phase 3 social ingestion

The CLI accepts one ticker and a source configuration as JSON. Use `--export` for an authorized CSV or JSON array, or `--run-actor` for an approved pilot.

```powershell
.\.venv\Scripts\python.exe -m src.ingestion.social_ingestion --ticker 0700.HK --source-config path/to/source.json --export path/to/authorized.csv
```

- Source configuration requires a lowercase `source` slug, a documented `permission_reference`, and a `fields` object that maps normalized names to provider column names. Map `post_id`, `post_text`, `published_at_utc`, and `source_url`. Authorized exports also need a source observation column mapped to `collected_at_utc`. Set `source_timezone` only when the provider documents the timezone of otherwise naive times. Optional fields include `ticker` and the four engagement counts.
- Actor mode also requires `actor_id`, an inspected `schema_reference`, and optionally static `actor_input` and an `input_fields` mapping from provider field names to runtime values. Available values are `ticker`, `code`, `codes`, `terms`, `query`, `window_start_utc`, `window_end_utc`, `window_start_local_date`, and `limit`. Keep the actor's own result limits enabled.
- On a cache miss actor mode requires `--approval-reference` and `--max-charge-usd`. The runner checks the free plan cap, submits one bounded run, and does not retry. Check Apify Console before retrying a timeout. Use `--limit` to cap returned items and `--cache-hours` to control snapshot reuse. Output is a ten-day snapshot in `data/raw/social/` for one ticker and source. Missing engagement remains blank, and a genuine zero remains zero. [Source permissions and candidate costs](reports/source_feasibility.md)

## Phase 4 sentiment and features

```powershell
.\.venv\Scripts\python.exe -m src.sentiment.analyzer
.\.venv\Scripts\python.exe -m src.features.build_features
.\.venv\Scripts\python.exe -m pytest -q
```

- The analyzer defaults to cache-only operation. For an approved, confirmed free-tier Gemini pilot, bound it with `--max-requests 1 --max-documents 5 --batch-size 5 --retries 0`. It supports English, Traditional Chinese and Korean news and social input. Its SQLite cache stores validated structured scores with the time they first became available. Retries count toward the request limit. Keep source permissions in mind before submitting any text. [Gemini project rate limits](https://aistudio.google.com/docs/rate-limits)
- Daily forecasts use the exchange calendar's scheduled close plus 15 minutes as the cutoff. The delay covers HKEX's closing auction. Only previously verified completed price sessions are written. Historical price indicators use the latest available OHLCV history as a reconstruction of past session prices. Point-in-time price revisions were not independently verified.
- News and social mentions are counted when first observed, and scores when first available. Publication, observation, and scoring all have to occur by the relevant cutoff. Each event is assigned to the interval after the previous exchange cutoff and through the current cutoff. Nothing is backfilled into an earlier session. Missing scores and ratios remain blank. An observed neutral score is zero.
- `data/processed/daily_features.csv` keeps `price_`, `news_`, and `social_` features distinguishable. Use the price block alone as the price baseline. Add the relevant modality block for each comparison. Keep the `target_` columns out of model inputs and train only on targets available before each validation cutoff. Targets require the immediately following exchange session, so missing price bars do not cause targets to jump sessions.
- `data/processed/feature_coverage.csv` reports completed, labeled, price-ready and sentiment-aligned rows per ticker. Raw news items can exist without a corresponding eligible training row.

The approved Gemini pilot scored five of the 19 collected articles in one free-tier request. Its results are cached and exported to `data/processed/sentiment.csv`. The scores became available after the latest saved trading-session cutoff, so the existing daily feature rows contain no aligned sentiment scores.

## Phase 5 models and validation

```powershell
.\.venv\Scripts\python.exe -m src.prediction.train
.\.venv\Scripts\python.exe -m src.prediction.evaluate
.\.venv\Scripts\python.exe -m src.prediction.predict
.\.venv\Scripts\python.exe -m pytest -q
```

- Split eligible observations by trading date across exchanges, with roughly 60% initial fit dates, 20% expanding-window validation dates across three blocks, and 20% final test dates. Every fit label must be available strictly before the earliest forecast cutoff in its next block. Validation labels used for selection must also be available strictly before the first test forecast. The final holdout is evaluated once per configuration selected using validation only.
- Ridge and Random Forest estimate next-session returns. The naive forecast assumes zero return. All three are evaluated on the same held-out rows. Model selection uses the mean of per-ticker validation MAPEs. MAE and RMSE are reported per ticker in local currency. Aggregate MAE and RMSE use errors as percentages of the prior close, averaged per ticker, along with macro MAPE and three-way sign accuracy. A flat forecast is correct for direction only when the next close is unchanged.
- `models/prediction_manifest.json` records the chosen model, tuned settings, data fingerprint, and variant status. Load only trusted project-generated joblib artifacts. The forecast command uses the frozen pretest model or baseline and derives the next date from each exchange calendar. The latest sentiment is timestamped in separate context columns and may postdate the forecast cutoff. The usage flags indicate whether the model consumes aligned sentiment.
- Under `data/processed/`, `validation_windows.csv` and `validation_scores.csv` record the splits and selection results. `test_predictions.csv` and `evaluation_metrics.csv` hold held-out results per ticker and in aggregate. `next_session_predictions.csv` has all ten forecasts, current closes, support and resistance, and available context. Preprocessing and feature selection use only permitted historical inputs and training windows.

See the [Phase 5 project plan](PROJECT_PLAN.md#phase-5-checkpoint) for historical news feasibility, authorization, and the difference between retrospectively scored archives and prospective evaluation.

## Phase 9 enterprise dashboard

The React workspace uses a read-only local FastAPI service. It reads existing research artifacts and shows unavailable values when artifacts are missing. The Market Overview includes an exchange filter, indexed completed closes, a news sentiment heatmap, and a sortable watchlist. The top navigation saves Light, Dark, or System in the browser. The Data Sources view lists assignment requirements and their current status.

Use Python 3.11 and either Node 20.19+ on the 20.x line or Node 22.12 and newer. From the repository root, open two PowerShell terminals.

**Backend**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

The API exposes a local OpenAPI schema and a health endpoint. [OpenAPI schema](http://127.0.0.1:8000/openapi.json) · [Health endpoint](http://127.0.0.1:8000/api/health)

**Frontend**

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open the [enterprise dashboard](http://127.0.0.1:5173). To test the production build locally, run `npm run build` and `npm run preview` from `frontend/`, then open the [preview](http://127.0.0.1:4173).

Run Python tests from the repository root with `.\.venv\Scripts\python.exe -m pytest tests backend/tests`. From `frontend/`, run `npm test`, `npm run typecheck`, and `npm run build`. Run `npx playwright install chromium` once, then use `npm run test:browser` to check the app against the local API. Playwright can use the existing servers or start both with the repository's virtual environment.

All seven enterprise pages read the local API. Market Overview shows the latest completed close by exchange. Market Explorer sorts and ranks the ten-stock universe, and Stock Analysis opens directly at `/stocks/<ticker>`. Sentiment Intelligence separates saved news scores, social coverage, and cutoff-aligned training rows. Price Forecasts distinguishes frozen forecasts from historical holdout predictions and reports actuals only when a completed target-session close is saved. Model Performance shows validation and holdout results independently. Data Sources reports saved artifacts and assignment gaps.

The enterprise API reads existing forecast files and frozen snapshots. It never generates a forecast when artifacts are missing. Saved model and provider artifacts are local and ignored by Git. The assignment still has open social coverage, cutoff-aligned sentiment evaluation, sentiment-driven prediction, and submission requirements. [Assignment compliance audit](reports/assignment_compliance.md)

## Phase 6 dashboard

Launch **HengSeng Intelligence** from the project root in PowerShell.

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open [the local dashboard](http://127.0.0.1:8501). The sidebar switches between market overview, stock rankings, stock analysis, sentiment analytics, model performance, and source status. Click a ranking column header to sort. Historical prices, forecast outputs, sentiment, and evaluation metrics come from local CSVs. The dashboard uses the saved model manifest and can regenerate a missing forecast locally using a trusted model produced by this project. It does not query provider APIs or load `.env`. Clicking a source article opens its publisher's site.

Generated data and model artifacts are ignored by Git. Run the ingestion, feature, and prediction steps under their existing approval gates to populate an empty checkout. The dashboard shows explicit unavailable states for missing artifacts. News context, social sentiment, and forecast direction are displayed separately.

## Phase 7 audit and pipeline

The [assignment compliance audit](reports/assignment_compliance.md) maps each requirement to evidence and records the remaining social, news-scoring, and submission gaps.

### Architecture and installation

- `src/ingestion/` reads provider data and stores separate price, news, and social files.
- `src/sentiment/` validates multilingual scores and caches completed requests in SQLite. `src/features/` builds daily, cutoff-aligned inputs.
- `src/prediction/` contains training, holdout evaluation, offline forecasts, and the prospective ledger. `pipeline.py` runs these stages, and `app.py` reads their saved outputs.

Use Python 3.11. Install with `python -m venv .venv` followed by `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`. For approved integrations, copy `.env.example` to an ignored local `.env` if one does not already exist. Supply `APIFY_TOKEN`, `EXA_API_KEY`, and `GEMINI_API_KEY` only for the provider stages you are authorized to run. Keep the template values blank. Rotate any exposed credentials and share replacements only through the approved private channel.

### End-to-end execution

```powershell
.\.venv\Scripts\python.exe pipeline.py --offline
.\.venv\Scripts\python.exe pipeline.py --offline --freeze-forecasts
.\.venv\Scripts\python.exe -m src.prediction.prospective compare
```

Offline mode rebuilds scores from saved results and cache, generates daily features, trains and evaluates eligible models, writes forecasts, and produces `data/processed/pipeline_report.md`. It uses no external APIs. Use the first command for a rebuild and the second when you intend to add a timestamped forecast snapshot. `--output-dir` and `--models-dir` support an isolated reproduction run.

For a supervisor-approved live run, choose `--online --approval-reference "<actual approval>"` and explicitly select each requested stage. `--refresh-prices` refreshes completed price bars. `--collect-news` requires an approved `--news-budget-usd`, and `--news-limit` bounds results per ticker. A social actor requires `--social-config`, a single `--ticker`, source permission and schema references, and an approved `--social-max-charge-usd`. Use `--social-export` with a permitted local file for an offline social import. Gemini requires `--gemini-requests` and `--gemini-free-tier-confirmed`. For approval limited to specific records, pass `--gemini-allowlist` with a JSON array of `[ticker, source_type, source, record_id]` keys. The Phase 7 news proposal is on hold.

### Evaluation and prospectivity

The price-only pipeline selects a model using chronological validation MAPE. Its final holdout uses 450 identical rows per method. The naive prior-close forecast scored 2.681% macro MAPE, Ridge 2.764%, and Random Forest 2.827%. The baseline was selected. No model used news or social sentiment because cutoff-aligned labeled coverage is zero.

The ledger records the actual UTC freeze time, stores independently named files with checksums, and calls a forecast prospective only when it is frozen after the source-session cutoff and before the next exchange session opens. Late snapshots remain labeled separately. Comparison uses the exact target trading date and requires a completed close observed by comparison time. Local time and checksums do not provide external attestation. The initial ten archived forecasts were already past target-session open, and no prospective result has been observed.

### Actors and unresolved scope

- `PJDFRxJdpPknN9nYn` (LIHKG), `xXFbG2oX6UpaPtcTC` (Naver), and `qcaXDIrJAsaGl7vUD` (Telegram) were verified through public Apify metadata. Each remains held for source permission or platform restrictions.
- `IggHZaRh9eGeJLTjP` (Daum market data) and `h4IM5lZDxLlFcQ3yx` (English-site Blind) were verified as reference actors. Neither qualifies for the required KRX social collection. [Verified actor details and documented pricing](reports/source_feasibility.md)
- No actor ran for this project. Two permitted social sources per exchange, genuine aligned sentiment, Tavily scope clarification, the repository link, credential handoff, and submission are unresolved. The [audit](reports/assignment_compliance.md) distinguishes completed implementation from blocked assignment requirements.

## Phase 8 submission preparation

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
.\.venv\Scripts\python.exe -m scripts.render_report
.\.venv\Scripts\python.exe -m src.prediction.prospective compare
```

The dashboard is available at [http://127.0.0.1:8501](http://127.0.0.1:8501). The visual report generator writes `reports/final_visual_report.html`, with Plotly bundled locally. The dashboard and report show each forecast’s target date and distinguish prospectively frozen entries from earlier saved forecasts.

The approved reporting run attempted 13 unscored articles in three free-tier Gemini requests. Five new scores passed structured validation. The cache now contains **10 of 19 articles across nine tickers**. Hyundai Motor still lacks a score. Eight approved articles remain unscored, and the held-back HSBC article remains outside the scoring set.

The approved Yahoo refresh verified all five KRX closing bars on 8 December using post-cutoff daily bars and matching regular-session quotes whose timestamps had reached the scheduled close. These inputs were isolated from the training price files. The prior-close forecasts for 9 December were frozen before the KRX session opened, with no sentiment inputs. HKEX did not pass the same timestamp check. The close check uses one provider and does not independently certify exchange record revisions.

The scheduled session cutoff establishes when a bar can be checked. The immutable forecast freeze is the conservative upper bound on data actually available to the forecast, including observations retrieved after the scheduled cutoff. The comparison CSV records that input cutoff without changing older snapshots.

The optional experimental sensitivity in `src/prediction/news_scenario.py` uses only scored news known at the forecast cutoff. For scores $s_i$ and relevance weights $w_i$ from the preceding ten days, its news score is $S=\sum_i w_i s_i/\sum_i w_i$. Its scenario close is $P_{baseline}(1 + bS/10000)$, where $b$ is an **uncalibrated** user-supplied sensitivity in basis points. The script leaves the scenario unavailable if no eligible score exists. No coefficient was selected for this submission, and no scenario accuracy or backtest is claimed.

The local Git commit includes source, configuration, tests, report generation code, and documentation. It excludes the supplied assignment, provider datasets, generated reports and model artifacts, and credentials. Retain separately authorized data and model files locally when running or demonstrating the project.

## Project layout

- `config/stocks.json` stores the stock universe, exchange time zones and currencies, and English, Traditional Chinese, and Korean search terms.
- `data/raw/` will hold provider records and `data/processed/` will hold normalized, time-aligned data.
- `src/ingestion/`, `src/sentiment/`, `src/features/`, and `src/prediction/` will house the pipeline stages.
- `models/`, `reports/`, and `tests/` are reserved for model artifacts, visual reports, and tests.

The planned stack uses Apify for social posts, Exa for news, yfinance for historical prices, Gemini for multilingual sentiment, Pandas and NumPy for processing, scikit-learn for modeling, Streamlit and Plotly for reporting, and pytest for testing. [Apify Python client](https://docs.apify.com/api/client/python/docs), [Exa Python SDK](https://github.com/exa-labs/exa-py), [Gemini API libraries](https://ai.google.dev/gemini-api/docs/libraries)

See [PROJECT_PLAN.md](PROJECT_PLAN.md) for the assignment checklist, forecast definition, validation design, and risks.
