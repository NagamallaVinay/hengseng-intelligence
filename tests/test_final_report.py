import pandas as pd
import pytest

from app import snapshot
from scripts.render_report import build_report
from src.ingestion.common import load_stocks
from src.ingestion.price_ingestion import completed_prices
from src.prediction.closing_snapshot import verify_close
from src.prediction.news_scenario import news_scenario


def test_post_close_snapshot_stays_separate_from_same_day_training():
    stock = load_stocks()["005930.KS"]
    session = pd.Timestamp("2026-12-08")
    now = pd.Timestamp("2026-12-08T07:00:00Z")
    quotes = {"regularMarketTime": int(pd.Timestamp("2026-12-08T06:30:19Z").timestamp()),
              "regularMarketPrice": 100, "currency": "KRW"}
    bars = pd.DataFrame({"trading_date": [session.date()], "close": [100], "retrieved_at_utc": [now]})
    result = verify_close(bars, quotes, stock, session, now)
    assert result.provider_quote_at_utc.iloc[0] == pd.Timestamp("2026-12-08T06:30:19Z")
    assert completed_prices(result, "KRX").empty
    with pytest.raises(ValueError, match="disagree"):
        verify_close(bars, {**quotes, "regularMarketPrice": 101}, stock, session, now)
    with pytest.raises(ValueError, match="did not reach"):
        verify_close(bars, {**quotes, "regularMarketTime": int(pd.Timestamp("2026-12-08T06:29Z").timestamp())},
                     stock, session, now)


def test_sensitivity_uses_only_cutoff_available_scores():
    forecast = pd.DataFrame([{
        "ticker": "005930.KS", "model_type": "naive", "forecast_date": "2026-12-09",
        "forecast_cutoff_utc": "2026-12-08T06:45:00Z", "predicted_next_close": 100,
    }])
    scores = pd.DataFrame([
        {"ticker": "005930.KS", "source_type": "news", "source": "exa", "record_id": identity,
         "published_at_utc": "2026-12-08T06:00Z", "observed_at_utc": "2026-12-08T06:10Z",
         "analyzed_at_utc": analyzed, "sentiment_score": score, "relevance_score": 1}
        for identity, analyzed, score in [("early", "2026-12-08T06:30Z", .5), ("late", "2026-12-08T06:46Z", -1)]
    ])
    output = news_scenario(forecast, scores, 100)
    assert output.eligible_news_count.iloc[0] == 1
    assert output.scenario_close.iloc[0] == pytest.approx(100.5)
    assert pd.isna(news_scenario(forecast, scores.tail(1), 100).scenario_close.iloc[0])


def test_html_is_self_contained_with_missing_artifacts(tmp_path):
    stocks = load_stocks()
    report = build_report(snapshot(tmp_path / "data", tmp_path / "models", stocks), stocks)
    assert "HengSeng Intelligence" in report and "No genuine social data were collected" in report
    assert "<script src=" not in report and "Plotly.newPlot" in report
    assert "0700.HK" in report and "005930.KS" in report
