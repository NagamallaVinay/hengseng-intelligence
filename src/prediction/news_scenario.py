"""Apply an optional, uncalibrated news sensitivity to a frozen prior-close forecast."""

import argparse
import math
from pathlib import Path

import pandas as pd

from src.ingestion.common import ROOT, write_csv


def news_scenario(predictions, scores, sensitivity_bps):
    if not math.isfinite(sensitivity_bps) or sensitivity_bps < 0 or sensitivity_bps >= 10_000:
        raise ValueError("sensitivity must be nonnegative and less than 10,000 basis points")
    scores = scores.loc[scores.source_type.eq("news")].copy()
    for field in ("published_at_utc", "observed_at_utc", "analyzed_at_utc"):
        scores[field] = pd.to_datetime(scores[field], utc=True, format="mixed", errors="coerce")
    if not predictions.model_type.eq("naive").all():
        raise ValueError("scenario requires a frozen prior-close baseline")
    results = []
    for row in predictions.itertuples():
        cutoff = pd.Timestamp(row.forecast_cutoff_utc)
        eligible = scores.loc[
            scores.ticker.eq(row.ticker)
            & scores.published_at_utc.ge(cutoff - pd.Timedelta(days=10))
            & scores.published_at_utc.le(scores.observed_at_utc)
            & scores.observed_at_utc.le(scores.analyzed_at_utc)
            & scores.analyzed_at_utc.le(cutoff)
            & scores.sentiment_score.between(-1, 1)
            & scores.relevance_score.gt(0) & scores.relevance_score.le(1)
        ].sort_values("analyzed_at_utc").drop_duplicates(["source", "record_id"])
        strength = (eligible.sentiment_score * eligible.relevance_score).sum() / eligible.relevance_score.sum() if len(eligible) else None
        results.append({
            "ticker": row.ticker, "forecast_date": row.forecast_date, "input_cutoff_utc": cutoff,
            "baseline_close": row.predicted_next_close, "eligible_news_count": len(eligible),
            "news_score": strength, "uncalibrated_sensitivity_bps": sensitivity_bps,
            "scenario_close": row.predicted_next_close * (1 + sensitivity_bps * strength / 10_000) if strength is not None else None,
            "status": "unvalidated_sensitivity_scenario" if strength is not None else "no_cutoff_eligible_news",
        })
    return pd.DataFrame(results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sensitivity-bps", type=float, required=True)
    parser.add_argument("--predictions", type=Path, default=ROOT / "data/processed/upcoming_session_predictions.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "data/processed/news_scenario.csv")
    args = parser.parse_args()
    predictions = pd.read_csv(args.predictions)
    scores = pd.read_csv(ROOT / "data/processed/sentiment.csv")
    write_csv(news_scenario(predictions, scores, args.sensitivity_bps), args.output)


if __name__ == "__main__":
    main()
