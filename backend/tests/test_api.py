import json
import socket

import pandas as pd
import pytest
from starlette.testclient import TestClient

pytest.importorskip("fastapi", reason="The enterprise API suite requires backend/requirements.txt.")

from backend.main import app, get_research
from backend.research import Research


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
        "/api/model-performance": {"selected_price_model": None, "metrics": []},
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
    assert news[0]["sentiment"]["score"] == 0
    assert news[0]["published_at"] == "2026-12-07T06:10:00+08:00"
    sentiment = next(item for item in client.get("/api/sentiment").json() if item["ticker"] == ticker)
    assert sentiment["news"]["label"] == "neutral"
    assert sentiment["social"] is None
    forecasts = json.loads(client.get("/api/forecasts").text, parse_constant=lambda value: pytest.fail(value))
    assert forecasts[0]["predicted_change_pct"] == 0 and forecasts[0]["support"] is None
    assert forecasts[0]["model_uses_news_sentiment"] is forecasts[0]["model_uses_social_sentiment"] is False
    assert client.get("/api/model-performance").json()["metrics"][0]["mape_pct"] == 0
