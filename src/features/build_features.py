"""Build point-in-time daily features and next-session targets."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from exchange_calendars import get_calendar

from src.ingestion.common import ROOT, load_stocks, write_csv
from src.ingestion.price_ingestion import CALENDARS, completed_prices
from src.sentiment.analyzer import OUTPUT, load_documents, utc


FINALIZATION_DELAY = pd.Timedelta(minutes=15)
KINDS = ("news", "social")


def feature_prices(prices, stock):
    return features_from_completed_bars(completed_prices(prices, stock["exchange"]), stock)


def features_from_completed_bars(prices, stock):
    """Derive features from bars verified complete by the caller."""
    if prices.empty:
        return prices.copy()
    calendar = get_calendar(CALENDARS[stock["exchange"]])
    prices["trading_date"] = pd.to_datetime(prices["trading_date"]).dt.normalize()
    prices = prices.sort_values("trading_date").drop_duplicates("trading_date", keep="first")
    first, last = prices.trading_date.iloc[[0, -1]]
    previous = calendar.previous_session(first)
    closes = calendar.schedule.loc[previous:last, "close"]
    frame = prices.set_index("trading_date").reindex(closes.index)
    frame["forecast_cutoff_utc"] = closes + FINALIZATION_DELAY
    frame["previous_cutoff_utc"] = frame.forecast_cutoff_utc.shift(1)
    close = frame.close
    volume = frame.volume
    frame["price_return_1"] = close.pct_change(fill_method=None)
    frame["price_return_5"] = close.pct_change(5, fill_method=None)
    for window in (5, 10, 20):
        frame[f"price_ma_{window}"] = close.rolling(window).mean()
    change = close.diff()
    average_gain = change.clip(lower=0).rolling(14).mean()
    average_loss = -change.clip(upper=0).rolling(14).mean()
    frame["price_rsi_14"] = (100 * average_gain / (average_gain + average_loss)).mask(
        average_gain.eq(0) & average_loss.eq(0), 50
    )
    frame["price_volatility_20"] = frame.price_return_1.rolling(20).std()
    frame["price_volume_ma_20"] = volume.rolling(20).mean()
    frame["price_volume_relative_20"] = volume.div(frame.price_volume_ma_20.where(frame.price_volume_ma_20.gt(0)))
    frame["price_volume_change_1"] = volume.pct_change(fill_method=None).replace([np.inf, -np.inf], np.nan)
    frame["price_support_20"] = frame.low.shift(1).rolling(20).min()
    frame["price_resistance_20"] = frame.high.shift(1).rolling(20).max()
    frame["target_next_close"] = close.shift(-1)
    frame["target_next_return"] = frame.target_next_close.div(close) - 1
    frame["target_available_at_utc"] = frame.forecast_cutoff_utc.shift(-1).where(frame.target_next_close.notna())
    frame.index.name = "trading_date"
    return frame.loc[close.notna()].reset_index()


def bucket_records(records, availability, features):
    """Assign each record to the first eligible exchange cutoff, using (prior, current]."""
    if records.empty:
        return records.assign(trading_date=pd.NaT)
    windows = features[["previous_cutoff_utc", "forecast_cutoff_utc", "trading_date"]].copy()
    windows["forecast_cutoff_utc"] = windows["forecast_cutoff_utc"].astype("datetime64[ns, UTC]")
    records = records.copy()
    records[availability] = records[availability].astype("datetime64[ns, UTC]")
    dated = pd.merge_asof(
        records.sort_values(availability), windows,
        left_on=availability, right_on="forecast_cutoff_utc", direction="forward",
    )
    return dated.loc[dated[availability].gt(dated.previous_cutoff_utc)]


def add_sentiment(features, documents, scores, ticker):
    frame = features.set_index("trading_date")
    relevant_documents = [item for item in documents if item["ticker"] == ticker]
    metadata = pd.DataFrame(relevant_documents, columns=[
        "source_type", "source", "record_id", "published_at_utc", "observed_at_utc",
    ])
    sentiment = scores.loc[scores.ticker.eq(ticker)].copy()
    for field in ("published_at_utc", "observed_at_utc", "analyzed_at_utc"):
        sentiment[field] = pd.to_datetime(sentiment[field].map(utc), utc=True)
    sentiment = sentiment.loc[
        sentiment.published_at_utc.le(sentiment.observed_at_utc)
        & sentiment.observed_at_utc.le(sentiment.analyzed_at_utc)
    ].sort_values("analyzed_at_utc").drop_duplicates(["source_type", "source", "record_id"])
    for kind in KINDS:
        mentions = bucket_records(metadata.loc[metadata.source_type.eq(kind)], "observed_at_utc", features)
        scored = bucket_records(sentiment.loc[sentiment.source_type.eq(kind)], "analyzed_at_utc", features)
        mention_groups = mentions.groupby("trading_date")
        score_groups = scored.groupby("trading_date")
        frame[f"{kind}_mentions"] = mention_groups.size().reindex(frame.index, fill_value=0)
        frame[f"{kind}_source_count"] = mention_groups.source.nunique().reindex(frame.index, fill_value=0)
        frame[f"{kind}_observed"] = frame[f"{kind}_source_count"].gt(0)
        frame[f"{kind}_scored_count"] = score_groups.size().reindex(frame.index, fill_value=0)
        frame[f"{kind}_sentiment_available"] = frame[f"{kind}_scored_count"].gt(0)
        frame[f"{kind}_sentiment_score"] = score_groups.sentiment_score.mean()
        for label in ("positive", "negative"):
            frame[f"{kind}_{label}_ratio"] = scored.sentiment_label.eq(label).groupby(scored.trading_date).mean()
    return frame.reset_index()


def build_dataset(prices_dir, news_dir, social_dir, output_dir):
    documents = load_documents(news_dir, social_dir)
    sentiment_path = output_dir / "sentiment.csv"
    scores = (
        pd.read_csv(sentiment_path, dtype={"ticker": str}) if sentiment_path.is_file()
        else pd.DataFrame(columns=OUTPUT)
    )
    compiled = []
    for ticker, stock in load_stocks().items():
        path = prices_dir / f"{ticker}.csv"
        if not path.is_file():
            print(f"{ticker}: price data unavailable")
            continue
        prices = pd.read_csv(path, dtype={"ticker": str})
        features = feature_prices(prices.loc[prices.ticker.eq(ticker)], stock)
        if not features.empty:
            compiled.append(add_sentiment(features, documents, scores, ticker))
    if not compiled:
        raise ValueError("No completed price data")
    features = pd.concat(compiled, ignore_index=True)
    features["price_features_ready"] = features.filter(regex="^price_").notna().all(axis=1)
    write_csv(features, output_dir / "daily_features.csv")
    coverage = features.assign(
        labeled=features.target_next_close.notna(),
        price_ready=features.target_next_close.notna() & features.price_features_ready,
        news_aligned=features.target_next_close.notna() & features.news_sentiment_available,
        social_aligned=features.target_next_close.notna() & features.social_sentiment_available,
    ).groupby(["exchange", "ticker"], as_index=False).agg(
        completed_rows=("trading_date", "size"), labeled_rows=("labeled", "sum"),
        price_ready_labeled_rows=("price_ready", "sum"),
        labeled_news_rows=("news_aligned", "sum"), labeled_social_rows=("social_aligned", "sum"),
    )
    raw_items = pd.DataFrame(documents, columns=["ticker", "source_type"])
    for kind in KINDS:
        counts = raw_items.loc[raw_items.source_type.eq(kind)].groupby("ticker").size()
        coverage[f"{kind}_ingested_items"] = coverage.ticker.map(counts).fillna(0).astype(int)
    write_csv(coverage, output_dir / "feature_coverage.csv")
    return coverage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prices-dir", type=Path, default=ROOT / "data/raw/prices")
    parser.add_argument("--news-dir", type=Path, default=ROOT / "data/raw/news")
    parser.add_argument("--social-dir", type=Path, default=ROOT / "data/raw/social")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/processed")
    args = parser.parse_args()
    try:
        coverage = build_dataset(args.prices_dir, args.news_dir, args.social_dir, args.output_dir)
    except ValueError as exc:
        print(str(exc))
        return 1
    print(coverage.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
