# HengSeng Intelligence research report

## Executive summary

The project implements timestamped market and sentiment ingestion, chronological price modeling, an immutable forecast ledger, and a read-only dashboard. The evidence covers 10 stocks, 19 Exa articles, 10 Gemini-scored articles, zero social posts, and zero eligible sentiment training rows. The established benchmark is price-only. Five genuinely prospective KRX forecasts matched actual closes, with **2.389% MAPE** and **0% directional accuracy** over one trading session.

## Research objective and architecture

The research question is whether sentiment information available at a decision cutoff improves next-session closing-price forecasts. The pipeline separates provider inputs, scoring, features, chronology-aware evaluation, and frozen outcomes. FastAPI serves saved evidence to the React dashboard. The separate Streamlit app also reads local artifacts. [Architecture and workflow](../README.md#architecture-and-workflow)

## Data and sentiment methodology

Five stocks each on HKEX and KRX were tracked. Historical prices use Yahoo Finance completed daily Close with auto-adjustment disabled. The Exa pilot produced 19 distinct stock-specific articles observed on December 8, 2026. Gemini returned 10 validated scores covering nine tickers. Scoring enforces ticker identity, label and score consistency, and source evidence for an explicit position. A SQLite cache retains scoring timestamps. Unavailable scores remain missing. No Apify actor supplied social records.

## Temporal safeguards and model selection

Availability is recorded separately for publication, observation, and scoring. Mentions and scores enter the first eligible exchange cutoff window based on when they became available. Labels are purged when they would not have been known before the next evaluation block. Three expanding chronological validation windows select hyperparameters by ticker-macro MAPE. An untouched holdout tests prior close, Ridge, and Random Forest using the same observations. Forecast snapshots retain their original UTC freeze times and checksums. Actuals match the exact exchange session, and prospective status requires freezing before target open.

## Historical price-only holdout

From October 1 through December 4, 2026, each model was evaluated on the same **450 observations**. Ticker-macro results:

- **Prior close** — MAPE 2.681%, directional accuracy 0.889%.
- **Ridge** — MAPE 2.764%, directional accuracy 46.444%.
- **Random Forest** — MAPE 2.827%, directional accuracy 44.444%.

Prior close had the lowest validation MAPE and was selected. [Holdout metrics](../demo/evaluation_metrics.csv) · [Validation scores](../demo/validation_scores.csv) · [Split metadata](../demo/validation_windows.csv)

## Frozen outcome evaluation

All **15** frozen entries have verified exact-session outcomes. The groups represent distinct forecast timing:

- **Five prospective KRX entries, December 9** — MAE KRW 11,040, RMSE KRW 18,622.67, MAPE **2.389%**, direction **0/5**.
- **Five after-open HKEX entries, December 8** — MAE HKD 2.832, RMSE HKD 4.659, MAPE 2.089%, direction 0/5.
- **Five retrospective KRX entries, December 8** — MAE KRW 8,500, RMSE KRW 16,178.69, MAPE 1.275%, direction 0/5.

The baseline predicts a flat close. A flat prediction counts as correct when the observed close is unchanged from the reference. The ten later-verified target closes were retrieved from Yahoo Finance on December 10, 2026, 18:57:54 through 18:58:02 UTC. Checks covered ticker, trading session, currency, timezone, price basis, and bar completeness. The other five retain their original verified post-close observations. [Aggregate outcomes](../demo/frozen_outcome_metrics.csv)

## Limitations and next evaluation

The news pilot has only one actual observation and scoring day. Alignment with verified outcome bars still leaves zero eligible sentiment training rows. No sentiment model was trained and no sentiment effect was estimated. The five prospective samples cover one session and correlated stocks. Neither the holdout nor the prospective baseline establishes directional predictive skill.

The next evaluation requires two authorized social sources per exchange, a ten-day sample for the tracked stocks, and more labeled cutoff-aligned dates. Once eligible, compare the price-only and sentiment variants on identical ticker-session rows and chronological windows, then assess a larger independently timed prospective sample. [Assignment matrix](assignment_compliance.md) · [Offline demonstration and reproduction](../demo/README.md)
