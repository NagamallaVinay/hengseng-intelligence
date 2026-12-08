import numpy as np
import pandas as pd
import pytest

from src.ingestion.common import load_stocks
from src.prediction.evaluate import close_from_return, direction, summarize
from src.prediction.predict import forecast
from src.prediction.train import (
    PRICE_INDICATORS, PRICE_LEVELS, eligible_rows, feature_matrix, fit_model,
    load_features, periods, predict_returns, validation_windows, window,
)


def test_global_window_excludes_same_day_and_unavailable_cross_exchange_labels():
    frame = pd.DataFrame({
        "ticker": ["0700.HK", "005930.KS", "0700.HK", "005930.KS", "0700.HK"],
        "trading_date": pd.to_datetime(["2026-10-28", "2026-10-29", "2026-10-29", "2026-10-30", "2026-10-30"]),
        "forecast_cutoff_utc": pd.to_datetime([
            "2026-10-28 08:15Z", "2026-10-29 06:45Z", "2026-10-29 08:15Z",
            "2026-10-30 06:45Z", "2026-10-30 08:15Z",
        ], utc=True),
        "target_available_at_utc": pd.to_datetime([
            "2026-10-29 08:15Z", "2026-10-30 06:45Z", "2026-10-30 08:15Z",
            "2026-11-02 06:45Z", "2026-11-02 08:15Z",
        ], utc=True),
    })
    training, holdout, cutoff = window(frame, [pd.Timestamp("2026-10-30")], frame)
    assert cutoff == pd.Timestamp("2026-10-30T06:45Z")
    assert training.index.tolist() == [0]
    assert holdout.index.tolist() == [3, 4]


def test_split_is_ordered_and_test_dates_are_not_in_validation():
    dates = pd.date_range("2026-01-01", periods=100)
    validation, test = periods(pd.DataFrame({"trading_date": dates[::-1]}))
    assert [len(span) for span in validation] == [7, 7, 6]
    assert validation[0][0] == dates[60]
    assert list(pd.DatetimeIndex(np.concatenate(validation))) == list(dates[60:80])
    assert list(test) == list(dates[80:])


def test_tuning_cannot_score_labels_at_or_after_first_test_cutoff():
    selection_cutoff = pd.Timestamp("2026-10-30T06:45Z")
    frame = pd.DataFrame({
        "trading_date": pd.to_datetime(["2026-10-29"] * 3),
        "forecast_cutoff_utc": [pd.Timestamp("2026-10-29T06:45Z")] * 3,
        "target_available_at_utc": [
            selection_cutoff - pd.Timedelta(minutes=1),
            selection_cutoff,
            selection_cutoff + pd.Timedelta(minutes=1),
        ],
    })
    folds = validation_windows(frame, [[pd.Timestamp("2026-10-29")]], frame, selection_cutoff)
    assert folds[0][1].index.tolist() == [0]


def test_dataset_rejects_label_available_at_its_own_forecast(tmp_path):
    path = tmp_path / "features.csv"
    pd.DataFrame([{
        "ticker": "0700.HK", "trading_date": "2026-10-30", "close": 100,
        "forecast_cutoff_utc": "2026-10-30T08:15Z", "target_available_at_utc": "2026-10-30T08:15Z",
        "target_next_close": 101, "target_next_return": 0.01,
    }]).to_csv(path, index=False)
    with pytest.raises(ValueError, match="later availability"):
        load_features(path)


def matrix_rows():
    frame = pd.DataFrame({
        "ticker": ["0700.HK", "005930.KS", "0700.HK"], "close": [100., 10000., 100.],
        "target_next_return": [0.01, -0.01, 0.005], "price_features_ready": [True] * 3,
        **{field: [1., 2., 100.] for field in PRICE_INDICATORS},
        **{field: [95., 9500., 101.] for field in PRICE_LEVELS},
    })
    for kind in ("news", "social"):
        frame[f"{kind}_sentiment_available"] = False
        for column in ("sentiment_score", "positive_ratio", "negative_ratio", "scored_count", "mentions", "source_count"):
            frame[f"{kind}_{column}"] = np.nan
    return frame


def test_price_preprocessing_fits_on_train_only_and_excludes_sentiment_and_targets():
    rows = matrix_rows()
    train, validation = rows.iloc[:2], rows.iloc[2:]
    matrix = feature_matrix(train, "price_only")
    assert not any(column.startswith(("target_", "news_", "social_")) for column in matrix)
    assert np.allclose(matrix.price_ma_20, [-0.05, -0.05])
    model = fit_model("ridge", {"alpha": 1.0}, train, "price_only")
    assert model.named_steps["columntransformer"].named_transformers_["numeric"].mean_[0] == 1.5
    assert len(predict_returns(model, validation, "price_only")) == 1
    assert eligible_rows(rows, "price_news").empty
    rows.loc[0, ["news_sentiment_available", "news_sentiment_score", "news_positive_ratio",
                 "news_negative_ratio", "news_scored_count", "news_mentions", "news_source_count"]] = [
        True, 0.0, 0.0, 0.0, 1, 1, 1,
    ]
    assert eligible_rows(rows, "price_news").index.tolist() == [0]
    assert eligible_rows(rows, "price_news_social").empty


def test_return_conversion_and_mixed_currency_metrics():
    assert np.allclose(close_from_return([100, 200], [0.1, -0.1]), [110, 180])
    assert direction([0.1, -0.1, 0]).tolist() == ["bullish", "bearish", "neutral"]
    with pytest.raises(ValueError, match="positive"):
        close_from_return(100, -1)
    actual = pd.DataFrame({
        "variant": "price_only", "ticker": ["0700.HK", "005930.KS"],
        "currency": ["HKD", "KRW"], "close": [100, 10000], "target_next_close": [110, 11000],
    })
    baseline = actual.assign(model="naive", predicted_close=actual.close)
    challenger = actual.assign(model="ridge", predicted_close=actual.target_next_close)
    summary = summarize(pd.concat([baseline, challenger]))
    naive = summary.loc[summary.scope.eq("ticker_macro") & summary.model.eq("naive")].iloc[0]
    assert pd.isna(naive.mae) and pd.isna(naive.rmse)
    assert naive.mae_pct_of_prior_close == pytest.approx(10)
    assert naive.mape_pct == pytest.approx(100 / 11)
    assert naive.direction_accuracy_pct == 0
    ticker_mae = summary.loc[summary.scope.eq("ticker") & summary.model.eq("naive"), "mae"]
    assert set(ticker_mae) == {10, 1000}
    ridge = summary.loc[summary.scope.eq("ticker_macro") & summary.model.eq("ridge")].iloc[0]
    assert ridge.mape_delta_vs_naive_pp == pytest.approx(-100 / 11)


def test_forecast_uses_calendar_and_displays_later_context_separately(tmp_path):
    rows = matrix_rows().iloc[[0]].assign(
        trading_date=pd.Timestamp("2026-12-04"),
        forecast_cutoff_utc=pd.Timestamp("2026-12-04T08:15Z"),
    )
    stocks = load_stocks()
    manifest = {"variants": {"price_only": {
        "status": "evaluated", "selected_model": "naive",
        "latest_fit_label_at_utc": "2026-10-01T00:00Z", "test_first_cutoff_utc": "2026-10-02T00:00Z",
    }}}
    context = {"0700.HK": {
        "sentiment_label": "positive", "sentiment_score": 0.9,
        "analyzed_at_utc": pd.Timestamp("2026-12-04T09:00Z"),
    }}
    item = forecast(rows, {"0700.HK": stocks["0700.HK"]}, manifest, tmp_path, context, "price_only").iloc[0]
    assert item.forecast_date.isoformat() == "2026-12-07"
    assert item.predicted_next_close == item.latest_completed_close == 100
    assert item.predicted_direction == "neutral"
    assert item.latest_sentiment_label_context == "positive"
    assert not item.latest_sentiment_context_available_at_cutoff
    assert not item.model_uses_news_sentiment
