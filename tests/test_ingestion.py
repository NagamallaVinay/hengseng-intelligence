import pandas as pd
import pytest

from src.ingestion import news_ingestion, price_ingestion
from src.ingestion.common import load_stocks, write_csv


STOCK = load_stocks()["0700.HK"]
NOW = pd.Timestamp("2026-12-08T12:00:00Z")


def test_prices_preserve_local_dates_and_missing_volume(tmp_path):
    history = pd.DataFrame(
        [[10, 12, 9, 11, None], [11, 13, 10, None, 500]],
        columns=price_ingestion.OHLCV,
        index=pd.DatetimeIndex(["2026-12-07", "2026-12-08"], tz="Asia/Hong_Kong"),
    )
    prices = price_ingestion.normalize_prices(history, STOCK, NOW)
    path = tmp_path / "prices.csv"
    write_csv(prices, path)
    saved = pd.read_csv(path)
    assert saved.trading_date.tolist() == ["2026-12-07"]
    assert saved.bar_timestamp_utc.tolist() == ["2026-12-06 16:00:00+00:00"]
    assert saved.currency.tolist() == ["HKD"]
    assert saved.volume.isna().all()


def test_price_fetch_requests_minimum_history_and_checks_currency(monkeypatch):
    class Ticker:
        history_metadata = {"currency": "USD"}

        def __init__(self, symbol):
            assert symbol == STOCK["ticker"]

        def history(self, **options):
            assert options["interval"] == "1d"
            assert options["auto_adjust"] is False
            assert pd.Timestamp(options["start"]) <= pd.Timestamp.now().normalize() - pd.DateOffset(months=6)
            return pd.DataFrame()

    monkeypatch.setattr(price_ingestion.yf, "Ticker", Ticker)
    with pytest.raises(ValueError, match="currency"):
        price_ingestion.fetch_prices(STOCK)
    with pytest.raises(ValueError, match="six"):
        price_ingestion.fetch_prices(STOCK, months=5)


def test_news_window_url_deduplication_and_optional_text():
    article = {
        "url": "https://example.com/article?utm_source=example",
        "title": "Example headline",
        "publishedDate": "2026-12-08T15:00:00+08:00",
    }
    results = [
        article,
        {**article, "url": "https://example.com/article#section"},
        {**article, "url": "https://example.com/old", "publishedDate": "2026-11-01T00:00:00Z"},
        {**article, "url": "https://example.com/future", "publishedDate": "2026-12-09T00:00:00Z"},
        {**article, "url": "https://example.com/undated", "publishedDate": None},
        {**article, "url": "https://example.com/date-only", "publishedDate": "2026-12-08"},
    ]
    news = news_ingestion.normalize_news(results, STOCK, NOW - pd.Timedelta(days=10), NOW, NOW)
    assert news.published_at_utc.tolist() == [pd.Timestamp("2026-12-08T07:00:00Z")]
    assert news.text.tolist() == [""]
    assert news.source_url.tolist() == [article["url"]]


def test_news_cache_reuses_result_and_respects_query_limit(tmp_path, monkeypatch):
    requests = []

    def search(_key, payload):
        requests.append(payload)
        return {"results": [], "costDollars": {"total": 0.007}}

    monkeypatch.setattr(news_ingestion, "exa_search", search)
    _, cost, cached = news_ingestion.fetch_news(STOCK, "test", 1, 6, tmp_path)
    assert (cost, cached) == (0.007, False)
    assert news_ingestion.fetch_news(STOCK, "", 1, 6, tmp_path)[1:] == (None, True)
    news_ingestion.fetch_news(STOCK, "test", 2, 6, tmp_path)
    assert [payload["numResults"] for payload in requests] == [1, 2]
    assert "0700.HK" in requests[0]["query"]
    assert pd.Timestamp(requests[0]["endPublishedDate"]) - pd.Timestamp(
        requests[0]["startPublishedDate"]
    ) == pd.Timedelta(days=10)


def test_missing_exa_key_fails_before_network():
    with pytest.raises(ValueError, match="EXA_API_KEY is missing"):
        news_ingestion.exa_search("", {})
