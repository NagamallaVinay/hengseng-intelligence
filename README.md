# HengSeng Intelligence

HengSeng Intelligence is an offline research dashboard for next-session closing-price forecasts across Hong Kong and South Korea. It compares price baselines, keeps forecast timing auditable, and shows when sentiment data is unavailable.

**Demonstrated with genuine data** ? 10 tracked stocks, 19 Exa articles, 10 Gemini-scored articles, and 15 verified frozen outcomes. Five outcomes came from forecasts frozen before the target market opened. The evaluated models use prices alone. No social posts or eligible sentiment training rows were collected.

[Quick start](#quick-start) ? [Offline demonstration](demo/README.md) ? [Research report](reports/final_research_report.md) ? [Assignment audit](reports/assignment_compliance.md)

![Model Performance in dark mode showing genuine aggregate holdout results](docs/images/model-performance.png)

## Research question and scope

Can news and social sentiment improve next-session price estimates over carrying forward the prior close? The project establishes the price-only benchmark and implements the collection, scoring, and alignment needed for a fair sentiment comparison. Source authorization and insufficient cutoff-aligned observations prevented that comparison.

## Architecture and workflow

```mermaid
flowchart LR
    Y[Yahoo Finance completed sessions] --> P[Price and next-session features]
    E[Exa news] --> T[Timestamped input store]
    A[Authorized Apify or permitted export] --> T
    T --> G[Gemini scores and SQLite cache]
    P --> F[Features available at session cutoff]
    G --> F
    F --> V[Expanding validation and held-out evaluation]
    V --> L[Frozen forecast ledger and exact-session outcomes]
    L --> D[Read-only FastAPI]
    T --> D
    V --> D
    D --> R[React dashboard]
```

- **Collection.** Store completed daily price bars and retain news publication and retrieval times. The Apify integration has permission, spending, and record limits. No actor was used in this research.
- **Scoring.** Validate structured Gemini responses against the source document, deduplicate by source identity, and retain the actual scoring time. Missing social sentiment stays missing.
- **Evaluation.** Join evidence only after observation and scoring. Select models on expanding chronological folds, then evaluate an untouched holdout. Freeze predictions with UTC timestamps and checksums, then match actuals by ticker and exchange session.
- **Stack.** Python 3.11, pandas, scikit-learn, exchange-calendars, SQLite, FastAPI, React, TypeScript, Vite, Lightweight Charts, Recharts, pytest, Vitest, and Playwright. The original Streamlit viewer remains available.

### Stocks

- **HKEX** ? Tencent (`0700.HK`), Alibaba (`9988.HK`), Xiaomi (`1810.HK`), BYD (`1211.HK`), HSBC (`0005.HK`).
- **KRX** ? Samsung Electronics (`005930.KS`), SK Hynix (`000660.KS`), Hyundai Motor (`005380.KS`), LG Electronics (`066570.KS`), Kia (`000270.KS`).

## Dashboard

Seven routes cover [Market Overview](docs/images/market-overview.png), [Market Explorer](docs/images/market-explorer.png), [Stock Analysis](docs/images/stock-analysis.png), [Sentiment Intelligence](docs/images/sentiment-intelligence.png), [Price Forecasts](docs/images/price-forecasts.png), [Model Performance](docs/images/model-performance.png), and [Data Sources](docs/images/data-sources.png). Features include ticker search, exchange filters, price charts, sentiment coverage, and forecast timing and outcome filters. Screenshots show the dark-theme clean checkout with the permitted aggregate metrics loaded. Pages that need private row-level research artifacts show their normal missing-data states.

## Quick start

On Windows, use Python 3.11 and Node.js 20.19+ on 20.x, or 22.12 and newer. From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
Push-Location frontend
npm.cmd ci
Pop-Location
.\start-dashboard.ps1
```

Open [the dashboard](http://127.0.0.1:5173). The launcher checks dependencies and localhost ports and prints a shutdown marker path. Press Ctrl+C to stop the servers started by the script. The original Streamlit app can be started separately with `.\.venv\Scripts\python.exe -m streamlit run app.py`.

For manual startup, run the backend from the root and the frontend in a second terminal:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

```powershell
Set-Location frontend
npm.cmd run dev
```

The dashboard and tests need no provider keys. For a separately approved live run, copy `.env.example` to the ignored root `.env` and set only the required provider variables. Keep keys out of Git, browser configuration, screenshots, and submission messages.

### Offline demonstration and testing

[Load the permitted aggregate bundle](demo/README.md) to populate the Model Performance page. All seven pages are available without research inputs. Exact replay requires the original authorized artifacts and is described separately in the bundle. A clean checkout will not show individual news, market bars, or ledger rows.

With Chrome installed:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
Push-Location frontend
npm.cmd test
npm.cmd run typecheck
npm.cmd run build
$env:PLAYWRIGHT_CHANNEL = 'chrome'
npm.cmd run test:browser -- --output (Join-Path $env:TEMP ("hengseng-tests-" + [guid]::NewGuid()))
Pop-Location
git diff --check
```

Browser tests start local services when needed. Artifact-dependent chart tests report explicit skips on a clean checkout. Navigation, accessibility, layout, and unavailable-data checks still run.

## Verified results

**Historical holdout** ? each price-only model used the same 450 observations. Ticker-macro MAPE was **2.681%** for prior close, **2.764%** for Ridge, and **2.827%** for Random Forest. The prior-close baseline was selected on validation.

**Genuine prospective evaluation** ? five KRX forecasts for December 9, 2026 were frozen before target open and matched completed closes. The prior-close baseline achieved **2.389% MAPE**, **KRW 11,040 MAE**, and **0% directional accuracy (0/5)**. The other ten matched outcomes were after-open or retrospective. Their metrics are reported separately. Five stocks in one session provide limited evidence of forward accuracy.

**Assignment limitations** ? two authorized social sources per exchange, the ten-day social sample, and sentiment-driven prediction remain blocked. No eligible labeled sentiment rows were available. [Compliance matrix](reports/assignment_compliance.md) ? [Forecast timing and metrics](demo/frozen_outcome_metrics.csv)
