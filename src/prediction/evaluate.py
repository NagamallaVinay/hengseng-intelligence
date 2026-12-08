"""Evaluate point forecasts in local currency and normalized percent units."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from src.ingestion.common import ROOT, write_csv


def close_from_return(current_close, predicted_return):
    current = np.asarray(current_close, dtype=float)
    returns = np.asarray(predicted_return, dtype=float)
    if not np.isfinite(current).all() or not np.isfinite(returns).all():
        raise ValueError("prediction inputs must be finite")
    if (current <= 0).any() or (returns <= -1).any():
        raise ValueError("predicted and current prices must be positive")
    return current * (1 + returns)


def direction(returns):
    return np.select([np.asarray(returns) > 0, np.asarray(returns) < 0],
                     ["bullish", "bearish"], default="neutral")


def metrics(predictions):
    current = predictions["close"].to_numpy(dtype=float)
    actual = predictions["target_next_close"].to_numpy(dtype=float)
    predicted = predictions["predicted_close"].to_numpy(dtype=float)
    error = predicted - actual
    normalized = 100 * error / current
    return {
        "rows": len(predictions),
        "mae": float(np.abs(error).mean()),
        "rmse": float(np.sqrt(np.square(error).mean())),
        "mae_pct_of_prior_close": float(np.abs(normalized).mean()),
        "rmse_pct_of_prior_close": float(np.sqrt(np.square(normalized).mean())),
        "mape_pct": float((100 * np.abs(error) / actual).mean()),
        "direction_accuracy_pct": float(100 * (np.sign(predicted - current) == np.sign(actual - current)).mean()),
    }


def summarize(predictions):
    keys = ["variant", "model", "ticker", "currency"]
    per_ticker = pd.DataFrame([
        {**dict(zip(keys, key)), "scope": "ticker", **metrics(group)}
        for key, group in predictions.groupby(keys, sort=True)
    ])
    aggregate = per_ticker.groupby(["variant", "model"], as_index=False).agg(
        rows=("rows", "sum"),
        mae_pct_of_prior_close=("mae_pct_of_prior_close", "mean"),
        rmse_pct_of_prior_close=("rmse_pct_of_prior_close", "mean"),
        mape_pct=("mape_pct", "mean"),
        direction_accuracy_pct=("direction_accuracy_pct", "mean"),
    ).assign(scope="ticker_macro")
    result = pd.concat([aggregate, per_ticker], ignore_index=True)
    baseline = result.loc[result.model.eq("naive"), ["variant", "scope", "ticker", "mape_pct"]]
    result = result.merge(
        baseline.rename(columns={"mape_pct": "naive_mape_pct"}),
        on=["variant", "scope", "ticker"], how="left", validate="many_to_one",
    )
    result["mape_delta_vs_naive_pp"] = result.mape_pct - result.naive_mape_pct
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions", type=Path, default=ROOT / "data/processed/test_predictions.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "data/processed/evaluation_metrics.csv")
    args = parser.parse_args()
    report = summarize(pd.read_csv(args.predictions, dtype={"ticker": str}))
    write_csv(report, args.output)
    print(report.loc[report.scope.eq("ticker_macro"), [
        "variant", "model", "rows", "mae_pct_of_prior_close", "rmse_pct_of_prior_close",
        "mape_pct", "direction_accuracy_pct", "mape_delta_vs_naive_pp",
    ]].to_string(index=False, float_format=lambda value: f"{value:.5f}"))


if __name__ == "__main__":
    main()
