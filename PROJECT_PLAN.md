# Project plan

The assignment gives a 5–7 day submission window. Our internal target is one day, subject to approval, source access, and enough historical data to evaluate a forecast.

## Assignment checklist

- [x] Read the complete assignment and configure five assets each for HKEX and KRX, with English and local-language keywords.
- [ ] Use Apify to collect the last 10 calendar days of posts from two distinct assignment-listed social sources per exchange. Search by ticker, cashtag, and keyword where the source supports them.
- [ ] Capture post timestamps, text, likes, reposts, views, and author follower counts. Normalize times to UTC, align records to price bars, and track unavailable fields.
- [ ] Ingest recent, relevant financial news with Exa for each asset, independently of the two social sources.
- [ ] Produce ticker, asset name, current price, sentiment, direction, position if any, and support and resistance levels for each asset. Show price as of the latest completed bar, with its timestamp and currency. Keep sentiment direction distinct from forecast price direction and treat a position as an optional report field.
- [ ] Produce a visual report per exchange with sorting by social mention count, sentiment score, and direction.
- [ ] Forecast n+1 price and compare predictions against actual prices on chronological out-of-sample periods and against a prior-close baseline.
- [ ] Prepare a GitHub or GitLab repository link and the verified Apify actor IDs used for reproduction. The assignment requests Apify and Exa tokens in the submission. Agree on a secure credential handoff with the recipient and keep secrets out of the repository and email body.
- [ ] Submit the final deliverables to gilad@crowdwisdomtrading.com. Confirm whether Tavily is required for submission because the email line mentions it and the technical requirements specify Exa for news.

## Forecast and validation assumptions

- Use daily bars for HKEX in `Asia/Hong_Kong` and KRX in `Asia/Seoul`. Preserve ticker leading zeros and exchange suffixes. Keep prices in HKD or KRW as configured.
- Define n as the latest completed exchange session at forecast time. Predict the close of the next trading session using the exchange calendar, including holidays and shortened sessions. Use the same price basis for the target, evaluation, and prior-close baseline.
- Use session n's close as the forecast cutoff. Store event and availability timestamps in UTC. Use only records and field values knowable by the cutoff. For historical replay, require evidence of original availability and exclude mutable engagement or follower counts without a point-in-time snapshot. Assign content arriving after a cutoff to a later forecast.
- Split chronologically by cutoff time across assets, hold out the latest period, and walk forward. Keep training rows only when their n+1 labels are already available at the start of the validation period. Fit preprocessing and tune models only within training windows. Report sample counts, price error by ticker in its local currency, and directional accuracy. Compare the sentiment model with both a prior-close price baseline and a price-only model on the same rows.

## Blockers and decisions

- **Apify actor access.** Start by checking LIHKG and Futu/Moomoo for HKEX and Naver Finance and Daum Finance for KRX. Candidate sources are provisional. Verify permitted access, compatibility with existing no-cost access, search inputs, usable timestamps, 10-day coverage, and output fields before selecting actors. Try another listed source if a candidate fails. Record gaps if fewer than two sources qualify for an exchange.
- **Historical sentiment coverage.** Ten calendar days of posts and recent news may yield too few aligned trading sessions for reliable out-of-sample evaluation. Check historical overlap and per-ticker coverage before training. If permitted, extend the point-in-time collection window or collect prospectively. If history is still insufficient, report the coverage and mark sentiment-model evaluation as insufficient.
- **Field coverage and symbol matches.** Some sources may omit engagement or follower counts. Preserve missing values. Check ambiguity for short aliases and bare numeric codes, and deduplicate posts and news before counting mentions.
- **API access and quotas.** Confirm access for Exa and Gemini and check the limits available without a purchase or subscription. Select a Gemini model after confirming access. Verify the proposed yfinance symbols and price history before modeling.

## Implementation sequence after approval

1. Verify providers and actor schemas, then collect social posts, news, and price bars.
2. Normalize and deduplicate records, score multilingual sentiment with Gemini, and aggregate features by ticker and forecast cutoff with Pandas and NumPy.
3. Evaluate a simple scikit-learn model with walk-forward validation if aligned history is sufficient. Use pytest to check parsing, cutoff alignment, and split boundaries.
4. Build the per-exchange Streamlit and Plotly report and prepare reproducibility instructions and submission material.

## Phase 2B checkpoint

- [x] Verify Apify and Gemini credentials via metadata and Exa credentials via one bounded stock news query.
- [x] Implement independent daily OHLCV and ten-day Exa news ingestion with local CSV storage.
- [x] Check live Yahoo Finance history for all ten stocks and smoke-test one Exa ticker.
- [ ] Confirm Gemini project inference quotas, Exa remaining credit, and social-source access. Keep the ingestion of social posts on hold pending approval.
- [ ] Before building features, use exchange calendar close times and point-in-time publication and retrieval evidence. Provider daily labels and in-progress bars require separate handling.

## Phase 3 checkpoint

- [x] Reassess authorized source routes and document candidate actor schemas and cost estimates.
- [x] Implement offline authorized-export ingestion and bounded Apify pilots, with normalized CSV output, ten-day filtering, and tests.
- [x] Restrict daily price CSVs to scheduled sessions observed after local midnight following the trading date.
- [ ] Obtain permission and a genuine ten-day sample from two distinct approved social sources per exchange. Obtain supervisor approval before a billable pilot.
- [ ] Wait for architect approval before sentiment analysis.

## Phase 4 checkpoint

- [x] Run the approved bounded Exa pilot. Reuse the Tencent cache and collect up to two results for each remaining ticker. Exa reported $0.063 for nine searches, within the approved $0.10 budget. Across the ten-day query window, 19 deduplicated articles cover all ten stocks.
- [x] Implement and test multilingual structured sentiment validation, request limits, retries, and caching. The supervisor verified the Gemini project's free tier and available quota before approving one request. Gemini returned five valid scores from five English, Traditional Chinese, and Korean articles in that request.
- [x] Build daily features and adjacent-session targets from completed price bars. Use a cutoff 15 minutes after scheduled exchange close and require both publication and original availability by cutoff for sentiment. Keep feature modalities distinguishable and unavailable scores missing.
- [ ] Collect sentiment prospectively for sufficient aligned sessions and obtain approved social-source access. The five pilot scores became available after the last saved price cutoff. They were cached without backfilling, so labeled news and social sentiment coverage remains zero.
- [ ] Wait for architect approval before training a prediction model.

## Phase 5 checkpoint

- [x] Train a Ridge and Random Forest on next-session returns and compare with a prior-close baseline. Use global date splits, expanding validation blocks, and a fixed final test period. Fit preprocessing only on training windows. Purge labels unavailable at each forecast block, including validation labels unavailable when the first test forecast must be issued.
- [x] Save models, frozen holdout predictions, per-ticker and normalized macro metrics, and all ten next-session forecasts. Choose the production forecast rule using validation macro MAPE. The outputs identify separately displayed sentiment and model-used sentiment.
- [ ] Evaluate price plus news and price plus news plus social after genuine cutoff-aligned data are available. A variant needs at least 30 eligible training dates and five eligible holdout dates in every fold and the final test. These are execution minimums. Broader prospective coverage is needed to assess reliability across tickers and market regimes.
- [ ] Preserve the frozen holdout for price comparisons. Historical news research and the next phase remain subject to architect approval.

The run used 2,130 eligible price rows. The three validation blocks scored 375 forecasts after purging validation labels unavailable at the first test cutoff. The frozen test fits used 1,670 rows. Each model scored the same 450 forecasts from 1 October through 4 December 2026. The baseline won on validation MAPE and had test MAPE of 2.6814%, versus 2.7643% for Ridge and 2.8271% for Random Forest. The latest saved completed bars are dated 7 December, and the selected baseline forecasts 8 December without sentiment inputs.

### Historical news feasibility

Exa Search can query old publication windows, but a parsed publication date is an estimate. The date filter controls candidate discovery. It cannot establish that the returned wording, corrected values, links, or article updates existed at the old cutoff. Cached content freshness is also independent of the historical cutoff. The ordinary search endpoint is suitable for archive discovery only. [Exa Search reference](https://exa.ai/docs/reference/search)

Exa Snapshot can pin returned text and metadata to a stored copy at or before a UTC cutoff. The Free plan excludes it. The Developer-plan trial supports a rolling five-month window, limited to 100 requests and up to ten search results or one Contents URL per request. Exa still uses current candidate retrieval signals, which can affect the reconstructed sample. A licensed historical news archive is a candidate only if the project already has authorized access and version metadata can be verified. HKEX announcements and equivalent regulator publications are potential timestamped disclosure inputs, subject to separate scope approval, and do not establish news or social coverage. [Exa Snapshot documentation](https://exa.ai/docs/search/snapshot) · [LSEG point-in-time news archive](https://www.lseg.com/en/data-analytics/financial-news-service/machine-readable-news) · [HKEX announcement archive](https://www2.hkexnews.hk/Listed-Company-Publications/Predefined-Documents/Summary-of-Announcements?sc_lang=en)

The supervisor approved a conditional archive-discovery cap of $0.03 using existing Exa credits. Four `auto` searches, one for each combination of an HKEX and a KRX ticker and two pretest cutoffs, with at most two results per query and no AI summaries, have an estimated cost of $0.028. The condition is an accessible source with independently verifiable pre-cutoff article versions. No such source was verified for the project, so no API calls or billing changes were made. [Exa pricing](https://exa.ai/pricing)

If a permitted archive becomes available, store the publisher's release timestamp, the version's capture or release timestamp, the requested cutoff, the archived content and hash, the request ID, and UTC retrieval and scoring times. Reject unverifiable versions and copies captured after cutoff. Retrospective scoring with a modern model can still reflect knowledge acquired after the historical date. Keep those rows and metrics separate from prospective validation. In a prospective run, freeze the text, score, model version, and forecast before the cutoff, then join the realized label after the next session. The five recent Gemini scores remain standalone context because none predates a saved price cutoff.
