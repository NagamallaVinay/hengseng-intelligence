"""Adapt the project's existing offline data views to typed public responses."""

from math import isfinite
from numbers import Real
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from app import last_value, latest_rows, scoped, snapshot, source_scores
from src.features.build_features import FINALIZATION_DELAY
from src.ingestion.common import ROOT, load_stocks

from . import schemas as api


def nullable(value):
    if pd.isna(value) or (isinstance(value, Real) and not isfinite(value)):
        return None
    return value


def instant(value, timezone="UTC"):
    parsed = pd.to_datetime(value, utc=True, errors="coerce")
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
    for name in ("forecast_cutoff_utc", "frozen_at_utc"):
        values[name] = instant(values[name])
    return api.Forecast(**values)


class Research:
    def __init__(self, data_dir: Path = ROOT / "data", model_dir: Path = ROOT / "models"):
        self.stocks = load_stocks()
        self.data = snapshot(data_dir, model_dir, self.stocks)
        prices = self.data["prices"]
        self.prices = prices.loc[
            prices.ticker.isin(self.stocks)
            & pd.to_datetime(prices.trading_date, format="%Y-%m-%d", errors="coerce").notna()
        ].sort_values("trading_date")
        self.scores = {kind: source_scores(self.data, kind) for kind in ("news", "social")}
        self.latest_prices = latest_rows(self.prices, "trading_date").set_index("ticker").to_dict("index")
        self.latest_scores = {
            kind: latest_rows(frame, "published_at_utc").set_index("ticker").to_dict("index")
            for kind, frame in self.scores.items()
        }
        saved = self.data["forecasts"].copy()
        if "latest_completed_date" in saved:
            saved = saved.sort_values("latest_completed_date", na_position="first", kind="stable")
        self.forecast_rows = saved.drop_duplicates("ticker", keep="last").set_index("ticker", drop=False).to_dict("index")
        self.session_cutoffs = {}
        if "forecast_cutoff_utc" in self.prices:
            known = self.prices[["ticker", "trading_date", "forecast_cutoff_utc"]].dropna()
            for ticker, label, cutoff in known.itertuples(index=False, name=None):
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
        return api.Stock(
            **{field: identity[field] for field in ("ticker", "name", "exchange", "currency", "timezone")},
            latest_bar=self.bar(latest, identity) if latest is not None else None,
            news_sentiment=sentiment(self.latest_scores["news"].get(ticker, {}), "news", timezone),
            social_sentiment=sentiment(self.latest_scores["social"].get(ticker, {}), "social", timezone),
            forecast=forecast_record(self.forecast_rows.get(ticker, {})),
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
        rows = scoped(self.data["news"], ticker).sort_values("published_at_utc", ascending=False).head(limit)
        scored = scoped(self.scores["news"], ticker).sort_values("analyzed_at_utc", kind="stable")
        by_url = scored.drop_duplicates("record_id", keep="last").set_index("record_id").to_dict("index")
        return [
            api.Article(
                headline=row["headline"] if pd.notna(row["headline"]) else row["article_id"],
                url=row["article_id"], published_at=instant(row["published_at_utc"], timezone),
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
                retrieved_at_utc=instant(last_value(rows, "retrieved_at_utc")),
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

    def model_performance(self):
        price_model = self.data["manifest"].get("variants", {}).get("price_only", {})
        metrics = []
        for row in self.data["metrics"].to_dict("records"):
            values = {name: nullable(row.get(name)) for name in api.ModelMetric.model_fields}
            if all(values[name] is not None for name in ("scope", "variant", "model")):
                metrics.append(api.ModelMetric(**values))
        return api.ModelPerformance(selected_price_model=price_model.get("selected_model"), metrics=metrics)

    def data_sources(self):
        prices = self.data["prices"]
        news = self.data["news"]
        scores = self.data["scores"]
        coverage = self.data["coverage"]
        return api.DataSources(
            sources=[
                api.DataSource(provider="Yahoo Finance", status="Saved" if not prices.empty else "Unavailable",
                               detail="Completed daily exchange sessions.",
                               last_observed_at_utc=instant(last_value(prices, "retrieved_at_utc"))),
                api.DataSource(provider="Apify", status="Collection blocked",
                               detail="Two permitted social sources per exchange and a genuine ten-day sample are outstanding.",
                               last_observed_at_utc=instant(last_value(self.data["social"], "collected_at_utc"))),
                api.DataSource(provider="Exa", status="Saved" if not news.empty else "Unavailable",
                               detail="Archived search results do not establish point-in-time availability.",
                               last_observed_at_utc=instant(last_value(news, "retrieved_at_utc"))),
                api.DataSource(provider="Gemini", status="Pilot saved" if not scores.empty else "Unavailable",
                               detail="The saved pilot is separate from forecast inputs.",
                               last_observed_at_utc=instant(last_value(scores, "analyzed_at_utc"))),
            ],
            assignment=[api.AssignmentItem(requirement=name, status=status) for name, status in (
                ("Five stocks per exchange with completed prices", "Complete" if set(prices.ticker) >= set(self.stocks) else "Incomplete"),
                ("Recent financial news for both exchanges", "Pilot collected" if set(news.ticker) >= set(self.stocks) else "Incomplete"),
                ("Two compliant social sources per exchange", "Blocked"),
                ("Multilingual sentiment scoring", "Pilot complete" if not scores.empty else "Unavailable"),
                ("Cutoff-aligned sentiment evaluation", "Aligned samples available" if coverage.labeled_news_rows.gt(0).any() else "Unavailable"),
                ("Chronological forecast validation", "Price-only complete" if not self.data["metrics"].empty else "Unavailable"),
                ("Visual reporting", "Dashboard available"),
                ("Reproducible social actor runs and repository link", "Pending"),
                ("Tavily clarification and credential handoff", "Pending"),
                ("Final assignment submission", "Pending"),
            )],
        )
