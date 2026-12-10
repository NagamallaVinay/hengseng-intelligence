import json

import pandas as pd
import pytest

from pipeline import parse_args
from src.ingestion.common import load_stocks
from src.prediction.prospective import compare_forecasts, freeze_forecasts, read_snapshot, summarize_outcomes


@pytest.mark.parametrize("flags", [
    ["--refresh-prices"],
    ["--collect-news", "--online", "--approval-reference", "review"],
    ["--gemini-requests", "1", "--online", "--approval-reference", "review"],
    ["--social-config", "source.json", "--ticker", "0700.HK", "--online", "--approval-reference", "review"],
])
def test_external_stages_require_approval_and_provider_limits(flags):
    with pytest.raises(SystemExit) as denied:
        parse_args(flags)
    assert denied.value.code == 2


def test_offline_and_authorized_export_do_not_require_api_flags():
    assert not parse_args([]).online
    export = parse_args(["--offline", "--social-config", "source.json", "--social-export", "sample.csv",
                         "--ticker", "0700.HK"])
    assert not export.online and export.social_export.name == "sample.csv"


@pytest.fixture
def sample_forecast():
    return pd.DataFrame([{
        "ticker": "0700.HK", "latest_completed_date": "2026-12-07",
        "forecast_cutoff_utc": "2026-12-07T08:15:00Z", "forecast_date": "2026-12-08",
        "predicted_next_close": 102.0, "model_type": "naive",
    }])


def test_snapshot_distinguishes_late_and_prospective_forecasts(tmp_path, sample_forecast):
    stocks = load_stocks()
    early, before = freeze_forecasts(sample_forecast, tmp_path, stocks, "2026-12-07T09:00:00Z")
    intraday, during = freeze_forecasts(sample_forecast, tmp_path, stocks, "2026-12-08T01:30:00Z")
    late, after = freeze_forecasts(sample_forecast, tmp_path, stocks, "2026-12-08T12:00:00Z")
    assert len({early, intraday, late}) == 3
    assert before == {"prospective": 1}
    assert during == {"after_target_open_nonprospective": 1}
    assert after == {"retrospective_after_target_close": 1}
    envelope = json.loads(early.read_text())
    envelope["payload"]["forecasts"][0]["predicted_next_close"] = 200.0
    early.write_text(json.dumps(envelope))
    with pytest.raises(ValueError, match="modified"):
        read_snapshot(early)


def test_comparison_uses_exact_session_and_only_completed_outcomes(tmp_path, sample_forecast):
    stocks = load_stocks()
    ledger, prices = tmp_path / "ledger", tmp_path / "prices"
    freeze_forecasts(sample_forecast, ledger, stocks, "2026-12-07T09:00:00Z")
    prices.mkdir()
    pd.DataFrame({
        "ticker": ["0700.HK"] * 3, "exchange": ["HKEX"] * 3,
        "trading_date": ["2026-12-07", "2026-12-08", "2026-12-08"],
        "close": [102, 106, 105],
        "retrieved_at_utc": ["2026-12-08T00:00Z", "2026-12-08T04:15Z", "2026-12-09T00:30Z"],
    }).to_csv(prices / "0700.HK.csv", index=False)
    pending = compare_forecasts(ledger, prices, stocks, "2026-12-08T13:00Z")
    assert pending.outcome_status.tolist() == ["awaiting_completed_close"]
    matched = compare_forecasts(ledger, prices, stocks, "2026-12-09T02:00Z")
    assert matched.timing.tolist() == ["prospective"]
    assert matched.input_data_cutoff_utc.tolist() == [pd.Timestamp("2026-12-07T09:00:00Z")]
    assert matched.actual_close.tolist() == [105]
    assert matched.abs_error.tolist() == [3]
    assert matched.abs_percentage_error.iloc[0] == pytest.approx(300 / 105)



def test_saved_verified_snapshots_match_and_score_flat_outcomes(tmp_path, sample_forecast):
    stocks = load_stocks()
    ledger, snapshots = tmp_path / "ledger", tmp_path / "closing_snapshots"
    saved, _ = freeze_forecasts(sample_forecast.assign(latest_completed_close=102.0), ledger, stocks, "2026-12-07T09:00Z")
    original = saved.read_bytes()
    snapshots.mkdir()
    bar = {
        "ticker": "0700.HK", "exchange": "HKEX", "currency": "HKD", "timezone": "Asia/Hong_Kong",
        "trading_date": "2026-12-08", "close": 102, "retrieved_at_utc": "2026-12-08T08:16Z",
        "provider_quote_at_utc": "2026-12-08T08:01Z", "verification": "historical_yahoo_daily_close",
    }
    path = snapshots / "close.csv"

    def compare(row, as_of="2026-12-09T01:00Z"):
        pd.DataFrame([row]).to_csv(path, index=False)
        return compare_forecasts(ledger, tmp_path / "prices", stocks, as_of, closing_dir=snapshots)

    assert compare(bar).outcome_status.item() == "awaiting_completed_close"
    later = {**bar, "retrieved_at_utc": "2026-12-09T00:30Z"}
    assert compare(later, as_of="2026-12-09T00:15Z").outcome_status.item() == "awaiting_completed_close"
    assert compare({**later, "trading_date": "2026-12-07"}).outcome_status.item() == "awaiting_completed_close"
    flat = compare(later)
    assert flat.actual_direction.item() == flat.predicted_direction.item() == "neutral"
    assert flat.direction_correct.item()
    assert summarize_outcomes(flat).direction_accuracy_pct.item() == 100
    quote = {**bar, "verification": "post_cutoff_yahoo_bar_and_regular_quote", "close": 103}
    assert compare({**quote, "provider_quote_at_utc": "2026-12-08T07:59Z"}).outcome_status.item() == "awaiting_completed_close"
    moved = compare(quote)
    assert moved.actual_direction.item() == "bullish" and not moved.direction_correct.item()
    assert summarize_outcomes(moved).mae.item() == 1
    assert saved.read_bytes() == original


def test_snapshot_rejects_target_that_skips_next_session(tmp_path, sample_forecast):
    skipped = sample_forecast.assign(forecast_date="2026-12-09")
    with pytest.raises(ValueError, match="immediately following"):
        freeze_forecasts(skipped, tmp_path, load_stocks(), "2026-12-07T09:00:00Z")
