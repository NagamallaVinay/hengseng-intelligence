# Assignment compliance audit

Audited 8 December 2026 against the complete text of [assignment.docx](../assignment.docx). The file is UTF-8 text with a `.docx` filename. The result is a working price-only research application with a small Exa news pilot. The required social inputs and sentiment-based price model are outstanding.


## Final requirement matrix

The assignment requires two distinct listed social sources per exchange. The repeated KRX list entries describe the same candidates. Exa news is additional.

| Requirement | Status | Evidence | Remaining limitation |
|---|---|---|---|
| Five assets per exchange and next-session Python pipeline | Completed | [Stock universe](../config/stocks.json), [pipeline](../pipeline.py), [coverage](../demo/coverage.json) | Ten configured and observed stocks. |
| Two listed social sources per exchange | Blocked | [Source and permissions review](source_feasibility.md) | No authorized pair for either exchange. |
| Ten days of Apify posts for all ten stocks using ticker, cashtag, and keywords | Blocked | [Actor wrapper](../src/ingestion/apify_client.py), [importer](../src/ingestion/social_ingestion.py) | No run was executed and no genuine social post was collected. |
| Social timestamps, text, likes, reposts, views, and author followers aligned with prices | Implemented but data unavailable | [Importer](../src/ingestion/social_ingestion.py), [feature builder](../src/features/build_features.py) | No social records to validate field availability or alignment. |
| Recent relevant Exa news | Completed | [Exa ingestion](../src/ingestion/news_ingestion.py), [coverage](../demo/coverage.json) | 19 distinct items. Limited pilot coverage. |
| Ticker, company, and available price | Completed | [Price ingestion](../src/ingestion/price_ingestion.py), [stock configuration](../config/stocks.json) | Prices are saved completed closes. |
| Per-ticker sentiment and direction | Partially completed | [Analyzer](../src/sentiment/analyzer.py), [coverage](../demo/coverage.json) | 10 scored articles across nine assets. Social sentiment and eligible alignment remain unavailable. |
| Position when explicitly mentioned | Completed | [Analyzer validation](../src/sentiment/analyzer.py) | Missing positions stay blank. |
| Support and resistance | Completed | [Price feature definitions](../src/features/build_features.py) | Uses prior 20-session lows and highs. |
| Visual ranking by mentions, sentiment, and direction per exchange | Partially completed | [Market Explorer](../docs/images/market-explorer.png), [Sentiment Intelligence](../docs/images/sentiment-intelligence.png) | No genuine social ranking. |
| Next-session prediction and out-of-sample checks | Partially completed | [Historical and prospective results](final_research_report.md) | Price-only results across 450 historical holdout observations and 15 frozen outcomes, of which five are genuinely prospective. |
| Next-session prediction based on at least two sentiment sources | Implemented but data unavailable | [Model eligibility](../demo/prediction_manifest.json), [validation windows](../demo/validation_windows.csv) | Zero eligible labeled sentiment rows. Sentiment models were not fitted or evaluated. |
| Repository link | Not implemented | [Publication checklist](submission_readiness.md) | Local repository prepared. Publication approval and remote link pending. |
| Reproducible actor IDs and Apify/Exa credential access | Not implemented | [Actor evidence](source_feasibility.md), [handoff plan](submission_readiness.md) | Candidate actor IDs only. No executed actor ID or credential handoff. |
| Submission email with requested provider information | Not implemented | [Publication checklist](submission_readiness.md) | Tavily scope and private handoff require clarification. |
| Five-to-seven-day submission window | Not implemented | Original assignment timeline | Receipt and submission dates have not been established. |

## Phases 10B and 10C sentiment alignment audit

### Available evidence and pending scoring

- The archive contains 19 distinct Exa articles across all 10 stocks and zero social posts. Publication timestamps span December 1 to December 8, 2026. All 19 were first observed on December 8 between 07:12 and 07:27 UTC. The 10 schema-valid Gemini scores were recorded between 07:34 and 08:14 UTC on December 8. They cover nine tickers and consist of six positive, three negative, and one neutral score. Hyundai Motor has no score.
- A cache-only check on a temporary copy recovered all 10 saved scores using the current model and prompt, with zero provider attempts. The nine unscored articles have saved body text. Eight remain eligible for context scoring under the prior content review, including one publisher-date estimate at midnight UTC. The HSBC item on hold stays excluded. The ignored local `data/processed/gemini_pending_context_allowlist.json` identifies the eight eligible records. A future scoring-only run can reuse the cache and submit two batches of at most five, with no retries, after the supervisor verifies free-tier eligibility and remaining quota and approves transfer of those excerpts. Preserve actual scoring times. The all-in-one pipeline also trains and generates forecasts, so it is outside this scoring-only approval.
- The existing features include mean sentiment, positive and negative ratios, mentions, scored counts and source counts, lagged price returns, and 20-session volatility. Confidence is stored on each score and is not a fitted feature. A single scoring day does not support a meaningful sentiment momentum measure. Social sentiment scores and ratios are missing, with zero observed posts.

### Strict alignment and evaluation feasibility

- The saved training history contains 2,450 completed price bars, 2,435 next-session labels, and 2,130 price-eligible labeled rows. It has zero cutoff-aligned news or social labeled rows. Reapplying the existing feature builder in memory with the 15 verified outcome bars yielded 2,465 bars, 2,450 labels and 2,145 price-eligible labeled rows. Genuine scoring timestamps map to nine ticker-sessions with no saved next-session label, five HKEX on December 8 and four KRX on December 9. There are still **zero** labeled news or social rows. The 19 observed articles map to ten ticker-sessions with no saved next-session label.
- No archived forecast had a score available before its original scheduled input cutoff. Four of the five prospective KRX tickers had a score before the later freeze timestamp. The frozen models used price inputs alone. See the Phase 10D section for the five prospective outcomes.
- A publication-only join, isolated from the verified availability pipeline, maps eight already-scored articles to seven labeled ticker-sessions on two dates. Including all 19 articles would put at most 17 articles into 14 labeled ticker-sessions across four dates, before review and scoring exclusions. Publication time is an assumption about availability in this mode. The sample is too sparse for a retrospective model experiment. The existing trainer requires at least 30 fitting dates and five held dates in each chronological window. Neither sentiment variant can be evaluated. A future ablation should compare the price-only estimators and their sentiment counterparts on the same eligible ticker-sessions within the same chronological windows, with an untouched holdout.
- The existing price-only holdout used the same 450 observations per model from October 1 to December 4, 2026. Ticker-macro MAPE was **2.681%** for prior close, **2.764%** for Ridge (+0.083 percentage points), and **2.827%** for Random Forest (+0.146 points). Directional accuracy was **0.889%**, **46.444%**, and **44.444%**, respectively. MAE and RMSE are available per currency and as prior-close percentages. These saved results establish the price-only benchmark. No sentiment gain was estimated.

### Readiness and reproducibility

- The existing stages support authorized collection, timestamped scoring and caching, cutoff alignment, gated chronological training, freezing, and exact-session outcome matching. No provider call, model fit on research data, or new freeze was performed in this audit. The dashboard continues to show news evidence, missing social coverage, unavailable sentiment models, the historical price-only holdout, and the separately matched frozen outcomes.
- For a lightweight demonstration, share only approved aggregate coverage and evaluation metrics, the model manifest and split metadata, and the permitted frozen ledger, comparisons, and actual-close provenance. These are stored in Git-ignored `data/processed/`, `data/raw/closing_snapshots/`, and `models/`. Exact offline replay also needs the approved minimal price history and point-in-time feature or source inputs corresponding to the manifest hash. News excerpts, article identifiers and score explanations, the SQLite cache, the local approval list, and credentials stay private unless separately cleared. Model binaries are unnecessary for demonstrating the saved results.
- The remaining requirements are two authorized social sources per exchange, a genuine ten-day sample, labeled cutoff-aligned sentiment coverage, a paired sentiment ablation, and independently verified sentiment-driven forecasts. The current news pilot does not satisfy the social-source requirement.

## Phase 10D outcome verification

- **Prospective outcomes verified.** All five KRX forecasts for the December 9, 2026 session matched the exact completed Yahoo Finance closes. MAE was KRW 11,040, RMSE KRW 18,622.67, MAPE 2.389%, and directional accuracy 0/5. This single-session price-only baseline sample has limited power to establish predictive performance.
- **Late categories kept separate.** All five December 8 HKEX after-open entries matched with MAE HKD 2.832, RMSE HKD 4.659, and MAPE 2.089%. All five December 8 KRX retrospective entries matched with MAE KRW 8,500, RMSE KRW 16,178.69, and MAPE 1.275%. Both groups had 0/5 directional accuracy. A flat forecast is correct only when the actual close equals the frozen reference close.
- **Provenance.** The ten new Yahoo daily closes were received on December 10, 2026 from 18:57:54 through 18:58:02 UTC. The target date, exchange calendar, symbol, currency, timezone, and prior-close price basis were checked using unadjusted daily `Close` (`auto_adjust=False`). Five December 8 KRX results retain their original verified observations. The original forecast JSON files and checksums are unchanged. [Per-stock comparisons](../data/processed/prospective_comparisons.csv). [Category metrics](../data/processed/frozen_outcome_metrics.csv)
- **Outstanding assignment scope.** Social source authorization, collection, cutoff-aligned sentiment coverage, and sentiment-driven evaluation remain unresolved. The earlier phase observations below document what was available at those checkpoints.

## Phase 8 update

- **Partially completed — News sentiment across ten tickers.** The three approved requests produced five new scores. The project has ten validated article scores across nine tickers. Hyundai Motor has no score. Eight approved articles remain unscored, and the held-back HSBC article remains excluded. Labeled training rows still contain no cutoff-aligned sentiment.
- **Partially completed — Prospective forecasts and outcome checks.** Five 9 December KRX forecasts were frozen after verification of the 8 December closes and before the target open. HKEX was not frozen because Yahoo regular-session timestamps did not reach the scheduled close on either attempt. The five frozen forecasts use the prior-close baseline with zero sentiment inputs. No subsequent completed actuals were present, so no prospective accuracy is available.
- **Partially completed — Assignment visual report.** The Streamlit dashboard and standalone local HTML report show both exchanges, forecast timing, scored news, model metrics, and missing social data. The social ranking portion remains incomplete.
- **Partially completed — Submission preparation.** Pins, source, configuration, tests, reporting code and documentation are prepared for a local commit. No collected datasets, trained binaries, standalone output reports, assessment file, or credentials are intended for redistribution without authorization. The remote repository link, Tavily clarification, reproducible actor runs, credential handoff, and submission email remain pending.

The following sections preserve earlier investigation and approval scope. The final matrix and Phase 10 updates reflect the latest verified state.

## Final bounded social-source investigation

This pass checked new provider-operated permissions, export, and licensed product routes. No previously rejected scraper route was retried.

- **AASTOCKS.** The official contact page provides a corporate inquiry channel, and its issuer announcement service provides permissioned announcements. Neither documents a historical user-comment export with post bodies and engagement. Ask corporate sales for a written content license and a ten-day ticker sample before considering it. [AASTOCKS contact](https://www.aastocks.com/tc/stocks/member/contactus.aspx) · [Issuer publication route](https://us.aastocks.com/en/stocks/member/announcenoticeorder.aspx)
- **ETNet.** The institutional Content Feed officially advertises news, expert commentary, quotes, and company data. It does not advertise retail user comments, account follower counts, or a historical community API. A separately licensed user-post export would be required. [ETNet Content Feed](https://www.etnet.com.hk/www/tc/product/ci_fdata_info.php)
- **Futu/Moomoo.** The privacy access route applies to an individual's own information and may exclude other users’ information. It does not provide a bulk community dataset or downstream AI permission. An authorized provider-side export with third-party use rights would be required. [Moomoo data access policy](https://www.moomoo.com/hans/privacy/common)
- **Daum Finance.** Kakao's supported Daum Cafe endpoint returns Cafe snippets, URLs, and timestamps, which is a different service from Daum Finance stock discussions. Kakao announced a suspension of new use and an April 2027 service end. No Finance-board export or delegated social data license was verified. [Official Daum Search API](https://developers.kakao.com/docs/en/daum-search/dev-guide) · [Provider service notice](https://devtalk.kakao.com/t/daum-api-daum-search-api-new-usage-suspension-and-end-of-service/152877/1)
- **Licensed alternatives.** MarketPsych Social Text documents historical raw and tagged posts with source and timestamp fields. LSEG MarketPsych Analytics and the WRDS edition offer broad global company or index sentiment and buzz, but are derived feeds. Context Analytics/Social Market Analytics documents licensed aggregated signals and offers insufficient evidence for all ten symbols and original local posts. No entitlement, ten-symbol HKEX/KRX coverage, two underlying approved providers per exchange, Traditional Chinese and Korean post depth, engagement schema, or Gemini processing rights were verified. A substitute requires architect approval and a vendor sample plus explicit license. [MarketPsych Social Text](https://www.marketpsych.com/solutions/social-media-text) · [MarketPsych WRDS edition](https://www.marketpsych.com/blog/marketpsych-on-wrds) · [Context Analytics API](https://sfactors.socialmarketanalytics.com/api/docs/search)

No social actor, trial, or provider collection request was started, and no paid billing was enabled.

## Unscored news review and proposal

The 14 unscored Exa rows were deduplicated and reviewed by title, timestamp, ticker match, and saved text availability. Thirteen are eligible for **context scoring once the supervisor approves using the saved excerpts with Gemini's free tier**:

- **HKEX, five eligible.** Alibaba's AI share-sale article and analyst target-price note, Xiaomi's buyback recap, BYD's sales and exports story, and HSBC's UOB banknotes transaction. The remaining HKEX item, the HSBC customer-withdrawal allegation, stays on hold because it centers on individual unverified claims.
- **KRX, eight.** Samsung's foundry losses and reported cooling company deal, the Samsung/SK Hynix foreign flow article scored for its mapped SK Hynix ticker, both Hyundai Motor management and sales items, the LG Electronics financial performance article, and both Kia results and industry outlook items.

Three eligible records carry a midnight UTC publisher-date estimate. Use those as context only, with no inference about intraday publication time. Treat news claims as attributed content. The pilot cannot create historical aligned sentiment.

Proposed limit is three free-tier requests of five, five, and three saved articles, capped at 4,500 characters per input. Use a document allowlist, zero automatic retries, and stop if entitlement or quota cannot be confirmed. No new Gemini requests were made.

## Execution and validation evidence

- [Pipeline](../pipeline.py) runs from cached data by default and gates live stages on explicit approval. [Pipeline summary](../data/processed/pipeline_report.md) records local counts and usage.
- [Forecast ledger](../data/processed/forecast_snapshots) uses append-only filenames, UTC freeze times, and content checksums. The first run froze ten rows. All were after the target session opened. Five were already past the target close cutoff, and the other five were intraday. [Comparison output](../data/processed/prospective_comparisons.csv) contains zero prospective rows and zero matched prospective outcomes. Local clocks and checksums provide an audit trail without independent time attestation.
- The isolated offline replay matched all eight output CSVs and reproduced both model files byte-for-byte. Provider calls and credential reads were blocked during the replay.
- The credential scan found zero matches across 39 shareable workspace paths and 27 Git-referenced blobs, with zero reachable commits and zero index entries. Provider key placeholders in the template are blank, and Git excludes the local credential file. Previously exposed credentials were handled in Phase 2. This audit does not establish rotation.
