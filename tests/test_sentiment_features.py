import json

import pandas as pd
import pytest
from exchange_calendars import get_calendar

from src.features.build_features import add_sentiment, feature_prices
from src.ingestion.common import load_stocks
from src.sentiment import analyzer


STOCK = load_stocks()["0700.HK"]


def result(index=0, **overrides):
    return {
        "index": index, "ticker": STOCK["ticker"], "sentiment_label": "neutral",
        "sentiment_score": 0, "confidence": 0.8, "direction": "neutral",
        "relevance_score": 1, "position": None, "reasoning": "Test fixture.",
        **overrides,
    }


def payload(*items):
    return json.dumps({"results": items}, ensure_ascii=False)


@pytest.mark.parametrize("invalid", [
    {"sentiment_score": 2}, {"sentiment_score": float("nan")}, {"confidence": -0.1},
    {"relevance_score": 1.01}, {"ticker": "9988.HK"}, {"index": 1},
    {"sentiment_label": "mixed"}, {"position": 7}, {"reasoning": ""},
    {"sentiment_label": "positive"}, {"position": "long"},
])
def test_validator_rejects_bad_structured_output(invalid):
    with pytest.raises(ValueError):
        analyzer.validate_batch(payload(result(**invalid)), [{**STOCK, "content": "Fixture."}])


def test_validator_reorders_results_and_rejects_duplicates():
    items = analyzer.validate_batch(
        payload(result(1, position="long"), result()), [STOCK, {**STOCK, "content": "Position: long."}]
    )
    assert [item["position"] for item in items] == [None, "long"]
    with pytest.raises(ValueError):
        analyzer.validate_batch(payload(result(), result()), [STOCK, STOCK])


def test_analyzer_retries_within_budget_and_reuses_cache(monkeypatch, tmp_path):
    now = pd.Timestamp.now(tz="UTC")
    entry = {
        "ticker": STOCK["ticker"], "company": STOCK["name"], "exchange": "HKEX",
        "source_type": "news", "source": "exa", "record_id": "fixture",
        "content": "測試 / 테스트 / test", "published_at_utc": now - pd.Timedelta(hours=2),
        "observed_at_utc": now - pd.Timedelta(hours=1),
    }
    replies = iter([(429, None, "1"), (200, payload(result()), None)])
    monkeypatch.setattr(analyzer, "gemini_request", lambda *_: next(replies))
    monkeypatch.setattr(analyzer.time, "sleep", lambda _: None)
    path = tmp_path / "cache.sqlite3"
    scored, attempts, status = analyzer.analyze([entry], path, key="test", max_requests=2)
    assert (attempts, status) == (2, 200)
    cached, attempts, _ = analyzer.analyze([entry], path)
    assert attempts == 0
    pd.testing.assert_frame_equal(scored, cached)


def sample_prices():
    dates = get_calendar("XHKG").sessions_in_range("2026-10-01", "2026-11-25")[:32]
    values = list(range(100, 100 + len(dates)))
    return pd.DataFrame({
        "trading_date": dates, "ticker": STOCK["ticker"], "close": values, "low": [x - 1 for x in values],
        "high": [x + 1 for x in values], "volume": 1000, "retrieved_at_utc": "2026-12-01T00:00:00Z",
    })


def test_features_are_backward_looking_and_label_only_the_next_session():
    prices = sample_prices()
    features = feature_prices(prices, STOCK)
    row = features.iloc[21]
    assert row.price_ma_5 == 119 and row.price_rsi_14 == 100
    assert row.price_support_20 == 100 and row.price_resistance_20 == 121
    assert row.target_next_close == 122
    without_next = feature_prices(prices.drop(index=22), STOCK)
    assert pd.isna(without_next.iloc[21].target_next_close)
    assert without_next.iloc[21].price_ma_5 == row.price_ma_5


def test_alignment_requires_observation_and_scoring_before_cutoff():
    daily = feature_prices(sample_prices(), STOCK)
    cutoff = daily.iloc[0].forecast_cutoff_utc
    old_article = {
        "ticker": STOCK["ticker"], "source_type": "news", "source": "exa",
        "record_id": "old", "published_at_utc": cutoff - pd.Timedelta(minutes=10),
        "observed_at_utc": (cutoff + pd.Timedelta(minutes=1)).as_unit("us"),
    }
    early_article = {**old_article, "record_id": "early", "observed_at_utc": cutoff - pd.Timedelta(minutes=1)}
    late_article = {
        **old_article, "record_id": "after", "published_at_utc": cutoff + pd.Timedelta(minutes=1),
        "observed_at_utc": cutoff + pd.Timedelta(minutes=2),
    }
    scores = pd.DataFrame([
        {**early_article, "analyzed_at_utc": cutoff, "sentiment_label": "neutral", "sentiment_score": 0.0},
        {**old_article, "analyzed_at_utc": cutoff + pd.Timedelta(hours=1), "sentiment_label": "positive", "sentiment_score": 0.8},
        {**late_article, "analyzed_at_utc": cutoff, "sentiment_label": "negative", "sentiment_score": -0.8},
    ])
    frame = add_sentiment(daily, [early_article, old_article, late_article], scores, STOCK["ticker"])
    assert frame.news_mentions.iloc[:2].tolist() == [1, 2]
    assert frame.news_sentiment_score.iloc[:2].tolist() == [0.0, 0.8]
    assert frame.news_sentiment_available.iloc[:3].tolist() == [True, True, False]
    assert pd.isna(frame.news_sentiment_score.iloc[2])
    assert frame.social_sentiment_score.isna().all()
