"""Adapt the project's existing offline data views to typed public responses."""

from math import isfinite
from numbers import Real
from pathlib import Path
import re
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import pandas as pd

from app import (
    FILES, REQUIRED, deduplicate_news, file_stamp, last_value, latest_rows,
    load_csv, model_manifest, raw_files, scoped, source_scores,
)
from src.features.build_features import FINALIZATION_DELAY
from src.ingestion.common import ROOT, load_stocks
from src.prediction.prospective import COMPARISON_FIELDS, read_snapshot

from . import schemas as api


def nullable(value):
    if pd.isna(value) or (isinstance(value, Real) and not isfinite(value)):
        return None
    return value


def instant(value, timezone="UTC"):
    parsed = pd.to_datetime(value, utc=True, errors="coerce", format="mixed")
    return parsed.to_pydatetime().astimezone(ZoneInfo(timezone)) if pd.notna(parsed) else None


def session_date(value):
    parsed = pd.to_datetime(value, errors="coerce")
    return parsed.date() if pd.notna(parsed) else None


def sentiment(row, source_type, timezone):
    score = nullable(row.get("sentiment_score"))
    label = row.get("sentiment_label")
    if score is None or not -1 <= score <= 1 or label not in ("positive", "negative", "neutral"):
        return None
    return api.Sentiment(
        label=label, score=score, source_type=source_type,
        published_at=instant(row.get("published_at_utc"), timezone),
    )


def forecast_record(row):
    if nullable(row.get("predicted_next_close")) is None:
        return None
    values = {name: nullable(row.get(name)) for name in api.Forecast.model_fields}
    for name in ("forecast_date", "latest_completed_date"):
        values[name] = session_date(values[name])
    for name in ("forecast_cutoff_utc", "frozen_at_utc", "input_cutoff_utc", "actual_observed_at_utc"):
        values[name] = instant(values[name])
    return api.Forecast(**values)


def saved_data(data_dir, model_dir):
    processed = data_dir / "processed"
    data = {key: load_csv(processed / name, REQUIRED[key]) for key, name in FILES.items()}
    data["closing_snapshots"] = raw_files(data_dir / "raw/closing_snapshots", REQUIRED["prices"])
    data["news"] = deduplicate_news(raw_files(data_dir / "raw/news", (
        "ticker", "published_at_utc", "retrieved_at_utc", "headline", "source_url",
    )))
    data["social"] = raw_files(data_dir / "raw/social", (
        "ticker", "source", "post_id", "collected_at_utc",
    )).dropna(subset=["ticker", "source", "post_id"]).drop_duplicates(["source", "post_id", "ticker"])
    manifest_path = model_dir / "prediction_manifest.json"
    data["manifest"] = model_manifest(manifest_path, file_stamp(manifest_path))
    upcoming = load_csv(processed / "upcoming_session_predictions.csv", (
        "ticker", "latest_completed_date", "predicted_next_close", "frozen_at_utc",
    )).dropna(subset=["frozen_at_utc"])
    if not upcoming.empty:
        data["forecasts"] = pd.concat([data["forecasts"], upcoming], ignore_index=True)
    return data


class Research:
    def __init__(self, data_dir: Path = ROOT / "data", model_dir: Path = ROOT / "models"):
        self.stocks = load_stocks()
        self.data_dir = data_dir
        self.data = saved_data(data_dir, model_dir)
        historical = self.data["prices"]
        snapshots = self.data["closing_snapshots"]
        prices = pd.concat([historical, snapshots], ignore_index=True) if not snapshots.empty else historical
        self.prices = prices.loc[
            prices.ticker.isin(self.stocks)
            & pd.to_datetime(prices.trading_date, format="%Y-%m-%d", errors="coerce").notna()
            & prices.close.map(lambda close: nullable(close) is not None)
        ].sort_values("trading_date", kind="stable").drop_duplicates(["ticker", "trading_date"], keep="last")
        self.scores = {kind: source_scores(self.data, kind) for kind in ("news", "social")}
        self.latest_prices = latest_rows(self.prices, "trading_date").set_index("ticker").to_dict("index")
        self.latest_scores = {
            kind: latest_rows(frame, "published_at_utc").set_index("ticker").to_dict("index")
            for kind, frame in self.scores.items()
        }
        self.coverage_rows = self.data["coverage"].drop_duplicates("ticker", keep="last").set_index("ticker").to_dict("index")
        positions = self.data["scores"].dropna(subset=["position"])
        positions = positions.loc[positions.position.astype(str).str.strip().ne("")]
        self.positions = latest_rows(positions, "published_at_utc").set_index("ticker").position.to_dict()
        saved = self.data["forecasts"].copy()
        if "latest_completed_date" in saved:
            saved = saved.sort_values("latest_completed_date", na_position="first", kind="stable")
        self.forecast_rows = saved.drop_duplicates("ticker", keep="last").set_index("ticker", drop=False).to_dict("index")
        self.session_cutoffs = {}
        if "forecast_cutoff_utc" in historical:
            known = historical[["ticker", "trading_date", "forecast_cutoff_utc"]].dropna()
            for ticker, label, cutoff in known.itertuples(index=False, name=None):
                if ticker in self.stocks:
                    self.session_cutoffs[self.stocks[ticker]["exchange"], label] = cutoff
        for ticker, row in self.forecast_rows.items():
            label, cutoff = row.get("latest_completed_date"), row.get("forecast_cutoff_utc")
            if ticker in self.stocks and pd.notna(label) and pd.notna(cutoff):
                self.session_cutoffs.setdefault((self.stocks[ticker]["exchange"], label), cutoff)

    def scheduled_close(self, exchange, trading_date, timezone):
        if trading_date is None:
            return None
        # The feature pipeline records official session close plus its finalization delay.
        # Provider bar stamps identify the trading day at local midnight.
        cutoff = self.session_cutoffs.get((exchange, trading_date.isoformat()))
        parsed = instant(cutoff, timezone)
        return parsed - FINALIZATION_DELAY if parsed is not None else None

    def bar(self, row, identity):
        trading_date = session_date(row["trading_date"])
        return api.Bar(
            trading_date=trading_date,
            scheduled_close_at=self.scheduled_close(identity["exchange"], trading_date, identity["timezone"]),
            retrieved_at_utc=instant(row.get("retrieved_at_utc")),
            **{name: nullable(row.get(name)) for name in ("open", "high", "low", "close", "volume")},
        )

    def tickers(self, exchange=None, query=""):
        query = query.strip().casefold()
        return [
            ticker for ticker, stock in self.stocks.items()
            if (exchange is None or stock["exchange"] == exchange)
            and query in f'{ticker} {stock["name"]}'.casefold()
        ]

    def stock(self, ticker):
        identity = self.stocks[ticker]
        timezone = identity["timezone"]
        latest = self.latest_prices.get(ticker)
        closes = self.price_rows(ticker, 2).close.tolist()
        change = 100 * (closes[-1] / closes[-2] - 1) if len(closes) == 2 and closes[-2] > 0 else None
        return api.Stock(
            **{field: identity[field] for field in ("ticker", "name", "exchange", "currency", "timezone")},
            latest_bar=self.bar(latest, identity) if latest is not None else None,
            news_sentiment=sentiment(self.latest_scores["news"].get(ticker, {}), "news", timezone),
            social_sentiment=sentiment(self.latest_scores["social"].get(ticker, {}), "social", timezone),
            forecast=forecast_record(self.forecast_rows.get(ticker, {})),
            price_change_pct=nullable(change),
            position=self.positions.get(ticker),
            coverage=self.coverage(ticker),
        )

    def coverage(self, ticker):
        news = scoped(self.data["news"], ticker)
        social = scoped(self.data["social"], ticker)
        news_scores = scoped(self.scores["news"], ticker)
        social_scores = scoped(self.scores["social"], ticker)
        valid_news = news_scores.sentiment_score.between(-1, 1)
        valid_social = social_scores.sentiment_score.between(-1, 1)
        row = self.coverage_rows.get(ticker, {})
        return api.Coverage(
            news_mentions=len(news), social_mentions=len(social),
            news_scored=news.loc[news.article_id.isin(news_scores.loc[valid_news, "record_id"])].shape[0],
            social_scored=social.loc[social.post_id.isin(social_scores.loc[valid_social, "record_id"])].shape[0],
            aligned_news_rows=nullable(row.get("labeled_news_rows")),
            aligned_social_rows=nullable(row.get("labeled_social_rows")),
        )

    def history(self, ticker, limit):
        identity = self.stocks[ticker]
        return api.StockHistory(
            ticker=ticker, timezone=identity["timezone"], currency=identity["currency"],
            bars=[self.bar(row, identity) for row in self.price_rows(ticker, limit).to_dict("records")],
        )

    def price_rows(self, ticker, limit):
        return scoped(self.prices, ticker).drop_duplicates("trading_date", keep="last").tail(limit)

    def articles(self, ticker, limit):
        timezone = self.stocks[ticker]["timezone"]
        rows = scoped(self.data["news"], ticker).sort_values("published_at_utc", ascending=False, na_position="last").head(limit)
        scored = scoped(self.scores["news"], ticker).sort_values("analyzed_at_utc", kind="stable")
        by_url = scored.drop_duplicates("record_id", keep="last").set_index("record_id").to_dict("index")
        return [
            api.Article(
                headline=row["headline"] if pd.notna(row["headline"]) else row["article_id"],
                url=row["article_id"], source=urlsplit(row["article_id"]).hostname,
                published_at=instant(row["published_at_utc"], timezone),
                sentiment=sentiment(by_url.get(row["article_id"], {}), "news", timezone),
            )
            for row in rows.to_dict("records")
        ]

    def overview(self, exchange):
        tickers = self.tickers(exchange)
        stocks = [self.stock(ticker) for ticker in tickers]
        freshness = []
        for market in sorted({stock.exchange for stock in stocks}):
            members = [stock for stock in stocks if stock.exchange == market]
            timezone = members[0].timezone
            rows = self.prices.loc[self.prices.ticker.isin(stock.ticker for stock in members)]
            last_session = session_date(last_value(rows, "trading_date"))
            freshness.append(api.ExchangeFreshness(
                exchange=market, timezone=timezone, latest_session=last_session,
                latest_scheduled_close_at=self.scheduled_close(market, last_session, timezone),
                retrieved_at_utc=instant(last_value(rows.loc[rows.trading_date.eq(last_session.isoformat())], "retrieved_at_utc") if last_session else None),
            ))
        series = []
        for ticker in tickers:
            rows = self.price_rows(ticker, 35)[["trading_date", "close"]]
            points = [
                api.PricePoint(trading_date=trading_date, close=close)
                for trading_date, close in rows.itertuples(index=False, name=None)
                if nullable(close) is not None
            ]
            if points:
                series.append(api.PriceSeries(ticker=ticker, points=points))
        news = self.data["news"]
        return api.Overview(
            tracked_assets=len(stocks), exchanges=len(freshness),
            news_articles=news.loc[news.ticker.isin(tickers), "article_id"].nunique(),
            assets_with_sentiment=sum(bool(stock.news_sentiment or stock.social_sentiment) for stock in stocks),
            freshness=freshness, market_series=series, stocks=stocks,
        )

    def forecast_ledger(self, exchange):
        processed = self.data_dir / "processed"
        comparisons = load_csv(processed / "prospective_comparisons.csv", tuple(COMPARISON_FIELDS))
        outcomes = comparisons.drop_duplicates(["snapshot_id", "ticker"], keep="last").set_index(
            ["snapshot_id", "ticker"],
        ).to_dict("index")
        completed = self.prices.set_index(["ticker", "trading_date"]).to_dict("index")
        tickers = set(self.tickers(exchange))
        records = []
        archived = set()
        for path in sorted((processed / "forecast_snapshots").glob("*.json")):
            try:
                payload = read_snapshot(path)
            except (OSError, ValueError, KeyError, TypeError):
                continue
            frozen = instant(payload["frozen_at_utc"])
            if frozen is None:
                continue
            for row in payload["forecasts"]:
                ticker = row.get("ticker")
                target = session_date(row.get("forecast_date"))
                if ticker not in tickers or target is None:
                    continue
                outcome = outcomes.get((payload["snapshot_id"], ticker), {})
                actual = nullable(outcome.get("actual_close"))
                observed = instant(outcome.get("actual_observed_at_utc"))
                if actual is None:
                    bar = completed.get((ticker, target.isoformat()), {})
                    observed = instant(bar.get("retrieved_at_utc"))
                    if observed is not None and observed > frozen:
                        actual = nullable(bar.get("close"))
                error = abs(actual - row["predicted_next_close"]) if actual is not None else None
                record = forecast_record({
                    **row, "snapshot_id": payload["snapshot_id"], "frozen_at_utc": frozen,
                    "input_cutoff_utc": row.get("input_data_cutoff_utc") or frozen,
                    "actual_close": actual, "actual_observed_at_utc": observed if actual is not None else None,
                    "abs_error": error, "abs_percentage_error": 100 * error / actual if actual else None,
                    "outcome_status": "matched_completed_close" if actual is not None else "awaiting_completed_close",
                })
                if record is not None:
                    records.append(record)
                    archived.add((ticker, record.forecast_date, record.model_type))
        for ticker in self.tickers(exchange):
            record = forecast_record(self.forecast_rows.get(ticker, {}))
            if record is not None and (ticker, record.forecast_date, record.model_type) not in archived:
                records.append(record)
        return records

    def model_performance(self, ticker=None):
        price_model = self.data["manifest"].get("variants", {}).get("price_only", {})
        metrics = []
        for row in self.data["metrics"].to_dict("records"):
            values = {name: nullable(row.get(name)) for name in api.ModelMetric.model_fields}
            if all(values[name] is not None for name in ("scope", "variant", "model")):
                metrics.append(api.ModelMetric(**values))
        validation = []
        for row in self.data["validation"].to_dict("records"):
            values = {name: nullable(row.get(name)) for name in api.ValidationResult.model_fields}
            if values["variant"] is not None and values["model"] is not None:
                validation.append(api.ValidationResult(**values))
        holdout = []
        if ticker is not None:
            for row in scoped(self.data["tests"], ticker).to_dict("records"):
                values = {name: nullable(row.get(name)) for name in api.HoldoutPoint.model_fields}
                values["trading_date"] = session_date(values["trading_date"])
                values["target_available_at_utc"] = instant(values["target_available_at_utc"])
                if all(values[name] is not None for name in ("trading_date", "target_next_close", "predicted_close", "model", "variant")):
                    holdout.append(api.HoldoutPoint(**values))
        manifest = self.data["manifest"]
        return api.ModelPerformance(
            selected_price_model=price_model.get("selected_model"), metrics=metrics, validation=validation, holdout=holdout,
            selection_metric=manifest.get("selection_metric"),
            unavailable_variants={
                key: value["reason"] for key, value in manifest.get("variants", {}).items()
                if value.get("status") == "unavailable" and isinstance(value.get("reason"), str)
            },
        )

    def data_sources(self):
        prices = self.prices
        news = self.data["news"]
        scores = self.data["scores"]
        coverage = self.data["coverage"]
        try:
            report = (self.data_dir / "processed/pipeline_report.md").read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            report = ""
        usage = re.search(r"Exa reported (\$[\d.]+) in this run\. Gemini made (\d+) inference attempts\.", report)
        sources = [
            ("Yahoo Finance", prices, "Saved", "retrieved_at_utc",
             "Historical market data. Saved completed daily bars and verified closing snapshots come from one provider.", None),
            ("Apify", self.data["social"].iloc[:0], "Collection blocked", "collected_at_utc",
             "Social actor orchestration. Two permitted sources per exchange and a ten-day sample are outstanding. Candidate platforms have access and reuse restrictions.", None),
            ("Exa", news, "Pilot saved", "retrieved_at_utc",
             "Financial news discovery. Archived search results do not establish historical availability at prediction cutoffs.",
             f"{usage[1]} reported in the last saved pipeline report." if usage else None),
            ("Gemini", scores, "Pilot saved", "analyzed_at_utc",
             "Multilingual sentiment scoring. Saved pilot scores are shown separately from historical cutoff-aligned inputs.",
             f"{usage[2]} inference attempts in the last saved pipeline report." if usage else None),
        ]
        return api.DataSources(
            sources=[api.DataSource(
                provider=provider, detail=detail, usage=recorded_usage,
                status=status if provider == "Apify" or not frame.empty else "Unavailable",
                last_observed_at_utc=instant(last_value(frame, time_column)),
                record_count=len(frame), asset_count=frame.ticker.nunique(),
                exchanges=sorted({self.stocks[ticker]["exchange"] for ticker in frame.ticker if ticker in self.stocks}),
            ) for provider, frame, status, time_column, detail, recorded_usage in sources],
            assignment=[api.AssignmentItem(requirement=name, status=status) for name, status in (
                ("Five stocks per exchange with completed prices", "Complete" if set(prices.ticker) >= set(self.stocks) else "Incomplete"),
                ("Recent financial news for both exchanges", "Pilot collected" if set(news.ticker) >= set(self.stocks) else "Incomplete"),
                ("Two compliant social sources per exchange", "Blocked"),
                ("Multilingual sentiment scoring", "Pilot complete" if not scores.empty else "Unavailable"),
                ("Social media collection", "Saved sample" if not self.data["social"].empty else "Unavailable"),
                ("Cutoff-aligned sentiment evaluation", "Aligned samples available" if (
                    coverage.labeled_news_rows.gt(0).any() or coverage.labeled_social_rows.gt(0).any()
                ) else "Unavailable"),
                ("Sentiment-driven prediction", "Evaluated artifact available" if any(
                    key != "price_only" and value.get("status") == "evaluated"
                    for key, value in self.data["manifest"].get("variants", {}).items()
                ) else "Unavailable"),
                ("Chronological forecast validation", "Price-only complete" if not self.data["metrics"].empty else "Unavailable"),
                ("Visual reporting", "Dashboard available"),
                ("Reproducible social actor runs and repository link", "Pending"),
                ("Tavily clarification and credential handoff", "Pending"),
                ("Final assignment submission", "Pending"),
            )],
        )
