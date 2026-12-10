import json
import socket

import pandas as pd
import pytest
from starlette.testclient import TestClient

pytest.importorskip("fastapi", reason="The enterprise API suite requires backend/requirements.txt.")

from backend.main import app, get_research
from backend.research import Research
from src.ingestion.common import load_stocks
from src.prediction.prospective import freeze_forecasts


@pytest.fixture
def client(tmp_path, monkeypatch):
    connect = socket.socket.connect

    def allow_loopback(sock, address):
        # Windows asyncio creates an internal socket pair over loopback.
        assert address[0] in ("127.0.0.1", "::1"), "The API accessed the network"
        return connect(sock, address)

    monkeypatch.setattr(socket.socket, "connect", allow_loopback)
    app.dependency_overrides[get_research] = lambda: Research(tmp_path / "data", tmp_path / "models")
    try:
        with TestClient(app, base_url="http://localhost") as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def write_csv(root, path, rows):
    target = root / "data" / path
    target.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(target, index=False)


def test_endpoints_handle_empty_artifacts(client):
    expected = {
        "/api/health": {"status": "ok"},
        "/api/stocks/0700.HK/news": [],
        "/api/forecasts": [],
        "/api/model-performance": {
            "selected_price_model": None, "metrics": [], "validation": [], "holdout": [],
            "selection_metric": None, "unavailable_variants": {},
        },
        "/api/forecasts?include_ledger=true": [],
    }
    for endpoint, payload in expected.items():
        response = client.get(endpoint)
        assert response.status_code == 200
        assert response.json() == payload

    overview = client.get("/api/overview").json()
    assert overview["tracked_assets"] == 10
    assert overview["market_series"] == []
    assert overview["assets_with_sentiment"] == overview["news_articles"] == 0
    assert all(record["latest_session"] is None for record in overview["freshness"])
    assert len(client.get("/api/stocks?exchange=KRX").json()) == 5
    assert client.get("/api/stocks?q=tEnCEnT").json()[0]["ticker"] == "0700.HK"
    detail = client.get("/api/stocks/0700.hk").json()
    assert detail["latest_bar"] is detail["news_sentiment"] is detail["forecast"] is None
    assert client.get("/api/stocks/0700.HK/history").json()["bars"] == []
    assert all(item["news"] is None and item["social"] is None for item in client.get("/api/sentiment").json())
    sources = client.get("/api/data-sources").json()
    assert any(item["status"] == "Blocked" for item in sources["assignment"])


def test_validation_read_only_and_local_origins(client):
    assert client.get("/api/stocks/MISSING.HK").status_code == 404
    assert client.get("/api/stocks/%2E%2E.V").status_code == 422
    assert client.get("/api/stocks?exchange=NYSE").status_code == 422
    assert client.get("/api/stocks/0700.HK/history?limit=0").status_code == 422
    assert client.get("/api/stocks/0700.HK/news?limit=101").status_code == 422
    assert client.post("/api/stocks").status_code == 405
    assert client.get("/api/health", headers={"Host": "external.test"}).status_code == 400
    allowed = "http://127.0.0.1:5173"
    response = client.get("/api/health", headers={"Origin": allowed})
    assert response.headers["access-control-allow-origin"] == allowed
    assert "access-control-allow-origin" not in client.get(
        "/api/health", headers={"Origin": "https://external.test"},
    ).headers


def test_saved_data_uses_local_sessions_and_distinguishes_missing_neutral_and_zero(client, tmp_path):
    ticker = "0700.HK"
    article = "https://example.test/stock-news"
    write_csv(tmp_path, "processed/daily_features.csv", [{
        "ticker": ticker, "trading_date": "2026-12-07", "open": 100, "high": 108,
        "low": 99, "close": 104, "volume": 0, "bar_timestamp_utc": "2026-12-06T16:00:00Z",
        "forecast_cutoff_utc": "2026-12-07T08:15:00Z",
        "retrieved_at_utc": "2026-12-08T07:00:00Z",
    }])
    write_csv(tmp_path, "raw/news/example.csv", [{
        "ticker": ticker, "headline": "Test article", "source_url": article,
        "published_at_utc": "2026-12-06T22:10:00Z", "retrieved_at_utc": "2026-12-07T08:00:00Z",
    }])
    write_csv(tmp_path, "processed/sentiment.csv", [{
        "ticker": ticker, "record_id": article, "source_type": "news", "sentiment_label": "neutral",
        "sentiment_score": 0, "direction": "neutral", "position": None,
        "published_at_utc": "2026-12-06T22:10:00Z", "analyzed_at_utc": "2026-12-07T08:00:00Z",
    }])
    write_csv(tmp_path, "processed/next_session_predictions.csv", [{
        "ticker": ticker, "predicted_next_close": 104, "predicted_change_pct": 0, "forecast_date": "2026-12-08",
        "model_type": "naive", "model_uses_news_sentiment": False, "model_uses_social_sentiment": False,
        "support": float("inf"),
    }])
    write_csv(tmp_path, "processed/evaluation_metrics.csv", [{
        "ticker": ticker, "variant": "price_only", "scope": "ticker", "model": "naive", "mape_pct": 0,
    }])

    overview = client.get("/api/overview?exchange=HKEX").json()
    assert (overview["tracked_assets"], overview["news_articles"], overview["assets_with_sentiment"]) == (5, 1, 1)
    assert overview["market_series"] == [{"ticker": ticker, "points": [{"trading_date": "2026-12-07", "close": 104}]}]
    assert overview["freshness"][0]["latest_scheduled_close_at"] == "2026-12-07T16:00:00+08:00"
    history = client.get(f"/api/stocks/{ticker}/history?limit=1").json()
    assert history["bars"][0]["volume"] == 0
    news = client.get(f"/api/stocks/{ticker}/news").json()
    assert news[0]["source"] == "example.test"
    assert news[0]["sentiment"]["score"] == 0
    assert news[0]["published_at"] == "2026-12-07T06:10:00+08:00"
    sentiment = next(item for item in client.get("/api/sentiment").json() if item["ticker"] == ticker)
    assert sentiment["news"]["label"] == "neutral"
    assert sentiment["social"] is None
    assert sentiment["coverage"] == {
        "news_mentions": 1, "social_mentions": 0, "news_scored": 1, "social_scored": 0,
        "aligned_news_rows": None, "aligned_social_rows": None,
    }
    forecasts = json.loads(client.get("/api/forecasts").text, parse_constant=lambda value: pytest.fail(value))
    assert forecasts[0]["predicted_change_pct"] == 0 and forecasts[0]["support"] is None
    assert forecasts[0]["model_uses_news_sentiment"] is forecasts[0]["model_uses_social_sentiment"] is False
    assert client.get("/api/model-performance").json()["metrics"][0]["mape_pct"] == 0


def test_closing_snapshot_updates_history_and_freshness_without_generating_forecast(client, tmp_path):
    ticker = "005930.KS"
    rows = [
        {"ticker": ticker, "trading_date": "2026-12-07", "open": 100, "high": 101, "low": 99,
         "close": 100, "volume": 1000, "retrieved_at_utc": "2026-12-08T05:00:00Z"},
        {"ticker": ticker, "trading_date": "2026-12-08", "open": 100, "high": 111, "low": 99,
         "close": 110, "volume": 2000, "retrieved_at_utc": "2026-12-08T08:16:00Z"},
    ]
    write_csv(tmp_path, "processed/daily_features.csv", rows[:1])
    write_csv(tmp_path, "raw/closing_snapshots/2026-12-08.csv", rows[1:])
    model_dir = tmp_path / "models"
    model_dir.mkdir()
    (model_dir / "prediction_manifest.json").write_text(json.dumps({
        "variants": {"price_only": {"selected_model": "naive"}},
    }), encoding="utf-8")
    data = client.get("/api/overview?exchange=KRX").json()
    assert data["market_series"][0]["points"][-1] == {"trading_date": "2026-12-08", "close": 110}
    assert data["freshness"][0]["latest_session"] == "2026-12-08"
    stock = client.get(f"/api/stocks/{ticker}").json()
    assert stock["price_change_pct"] == pytest.approx(10)
    assert stock["forecast"] is None
    assert client.get("/api/forecasts").json() == []


def test_frozen_forecast_uses_same_asset_and_target_session_for_actual(client, tmp_path):
    ticker = "0700.HK"
    frozen = "2026-12-07T09:00:00Z"
    freeze_forecasts(pd.DataFrame([{
        "ticker": ticker, "latest_completed_date": "2026-12-07", "latest_completed_close": 100,
        "forecast_cutoff_utc": "2026-12-07T08:15:00Z", "forecast_date": "2026-12-08T00:00:00.000",
        "predicted_next_close": 100, "model_type": "naive", "feature_variant": "price_only",
    }]), tmp_path / "data/processed/forecast_snapshots", load_stocks(), frozen)
    assert client.get("/api/forecasts?include_ledger=true&exchange=KRX").json() == []
    [row] = client.get("/api/forecasts?include_ledger=true&exchange=HKEX").json()
    assert row["timing"] == "prospective" and row["outcome_status"] == "awaiting_completed_close"
    assert row["input_cutoff_utc"] == frozen and row["actual_close"] is None
    write_csv(tmp_path, "raw/closing_snapshots/2026-12-08.csv", [
        {"ticker": ticker, "trading_date": "2026-12-08", "open": 100, "high": 110, "low": 100,
         "close": 110, "volume": 100, "retrieved_at_utc": "2026-12-08T09:00:00Z"},
        {"ticker": "9988.HK", "trading_date": "2026-12-08", "open": 101, "high": 120, "low": 100,
         "close": 120, "volume": 100, "retrieved_at_utc": "2026-12-08T09:00:00Z"},
    ])
    [row] = client.get("/api/forecasts?include_ledger=true").json()
    assert row["outcome_status"] == "matched_completed_close"
    assert row["actual_close"] == 110 and row["abs_error"] == 10
    assert row["abs_percentage_error"] == pytest.approx(100 * 10 / 110)


def test_model_validation_and_asset_holdout_remain_separate(client, tmp_path):
    write_csv(tmp_path, "processed/validation_scores.csv", [{
        "variant": "price_only", "model": "naive", "validation_rows": 10, "validation_mape_pct": 1,
    }])
    write_csv(tmp_path, "processed/test_predictions.csv", [
        {"ticker": ticker, "variant": "price_only", "model": "naive", "currency": "HKD",
         "trading_date": "2026-10-01", "target_available_at_utc": "2026-10-02T08:15:00Z",
         "target_next_close": 100, "predicted_close": 101}
        for ticker in ("0700.HK", "9988.HK")
    ])
    data = client.get("/api/model-performance?ticker=0700.hk").json()
    assert data["validation"][0]["validation_rows"] == 10
    assert data["metrics"] == []
    assert [row["ticker"] for row in data["holdout"]] == ["0700.HK"]
    assert client.get("/api/model-performance").json()["holdout"] == []
    assert client.get("/api/model-performance?ticker=XXXX.HK").status_code == 404
