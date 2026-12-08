import pandas as pd
from streamlit.testing.v1 import AppTest

from app import PAGES, deduplicate_news, ranking_frame, sentiment_status, snapshot
from src.ingestion.common import load_stocks


def test_missing_sentiment_and_observed_neutral_are_distinct(tmp_path):
    assert sentiment_status(float("nan"), "neutral") == "Unavailable"
    assert sentiment_status(0.0, "neutral") == "Neutral"
    stocks = load_stocks()
    data = snapshot(tmp_path / "data", tmp_path / "models", stocks)
    data["scores"] = pd.DataFrame([{
        "ticker": "0700.HK", "record_id": "sample", "source_type": "news",
        "published_at_utc": "2026-12-01T04:00Z", "analyzed_at_utc": "2026-12-01T05:00Z",
        "sentiment_label": "neutral", "sentiment_score": 0.0, "direction": "neutral", "position": None,
    }])
    rows = ranking_frame(data, stocks).set_index("ticker")
    assert rows.at["0700.HK", "news_status"] == "Neutral"
    assert rows.at["0700.HK", "social_status"] == "Unavailable"
    assert rows.at["0700.HK", "news_sentiment_score"] == 0
    assert pd.isna(rows.at["0700.HK", "social_sentiment_score"])
    assert pd.isna(rows.at["0700.HK", "predicted_direction"])


def test_article_caches_are_deduplicated_and_unsafe_links_are_excluded():
    frame = pd.DataFrame({
        "ticker": ["0700.HK"] * 4,
        "source_url": ["https://example.test/story?utm_source=test", "https://example.test/story#body",
                       "javascript:alert(1)", "https://user:password@example.test/"],
        "retrieved_at_utc": ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"],
    })
    assert deduplicate_news(frame).article_id.tolist() == ["https://example.test/story"]


def test_dashboard_sections_handle_missing_artifacts(tmp_path):
    app = AppTest.from_string(
        f"from app import main\nmain({str(tmp_path / 'data')!r}, {str(tmp_path / 'models')!r})"
    ).run(timeout=30)
    for page in PAGES:
        app.sidebar.radio[0].set_value(page).run(timeout=30)
        assert not app.exception, f"{page}: {app.exception}"
    assert any("Saved project status" in caption.value for caption in app.caption)
