"""Forecast the next exchange session from the latest completed feature row."""

import argparse
import json
from pathlib import Path

import pandas as pd
from exchange_calendars import get_calendar
from joblib import load

from src.ingestion.common import ROOT, load_stocks, write_csv
from src.ingestion.price_ingestion import CALENDARS
from src.prediction.evaluate import close_from_return, direction
from src.prediction.train import VARIANTS, eligible_rows, load_features, predict_returns


def latest_context(path, now):
    if not path.is_file():
        return {}
    scores = pd.read_csv(path, dtype={"ticker": str})
    for column in ("published_at_utc", "observed_at_utc", "analyzed_at_utc"):
        scores[column] = pd.to_datetime(scores[column], utc=True, format="mixed")
    available = scores.loc[
        scores.published_at_utc.le(scores.observed_at_utc)
        & scores.observed_at_utc.le(scores.analyzed_at_utc)
        & scores.analyzed_at_utc.le(now)
        & scores.sentiment_score.notna()
    ]
    return (
        available.sort_values(["published_at_utc", "analyzed_at_utc"])
        .drop_duplicates("ticker", keep="last").set_index("ticker").to_dict("index")
    )


def forecast(features, stocks, manifest, model_dir, context, variant):
    info = manifest["variants"][variant]
    if info["status"] != "evaluated":
        raise ValueError(f"{variant} unavailable: {info['reason']}")
    last_label = pd.Timestamp(info["latest_fit_label_at_utc"])
    evaluation_start = pd.Timestamp(info["test_first_cutoff_utc"])
    chosen = info["selected_model"]
    model = None if chosen == "naive" else load(model_dir / info["model_files"][chosen])
    latest = features.sort_values("trading_date").drop_duplicates("ticker", keep="last")
    known = latest.set_index("ticker", drop=False)
    complete = set(eligible_rows(latest, variant).ticker)
    reports = []
    for ticker, stock in stocks.items():
        if ticker not in known.index:
            raise ValueError(f"{ticker} has no completed stock price rows")
        row = known.loc[ticker]
        cutoff = row.forecast_cutoff_utc
        if cutoff <= last_label or cutoff < evaluation_start:
            raise ValueError(f"{ticker} forecast cutoff predates the frozen model selection")
        calendar = get_calendar(CALENDARS[stock["exchange"]])
        date = calendar.next_session(row.trading_date).date()
        fallback = model is not None and ticker not in complete
        used_model = "naive" if fallback else chosen
        predicted_return = float(predict_returns(
            None if fallback else model, known.loc[[ticker]], variant
        )[0])
        coverage = "complete_variant_features"
        if ticker not in complete:
            coverage = "missing_variant_features_prior_close"
        elif variant == "price_only":
            has_sentiment = any(row.get(f"{kind}_sentiment_available") == True for kind in ("news", "social"))
            coverage = "price_only_aligned_sentiment_unused" if has_sentiment else "price_only_no_aligned_sentiment"
        item = context.get(ticker, {})
        analyzed = item.get("analyzed_at_utc")
        reports.append({
            "ticker": ticker, "asset_name": stock["name"], "exchange": stock["exchange"],
            "currency": stock["currency"], "latest_completed_date": row.trading_date.date(),
            "latest_completed_close": row.close, "forecast_cutoff_utc": cutoff, "forecast_date": date,
            "predicted_next_close": float(close_from_return(row.close, predicted_return)),
            "predicted_change_pct": predicted_return * 100,
            "predicted_direction": direction([predicted_return])[0],
            "support": row.price_support_20, "resistance": row.price_resistance_20,
            "model_type": used_model, "feature_variant": variant,
            "model_uses_news_sentiment": used_model != "naive" and "news" in VARIANTS[variant],
            "model_uses_social_sentiment": used_model != "naive" and "social" in VARIANTS[variant],
            "data_coverage": coverage,
            "latest_sentiment_label_context": item.get("sentiment_label"),
            "latest_sentiment_score_context": item.get("sentiment_score"),
            "latest_sentiment_source_type_context": item.get("source_type"),
            "latest_sentiment_published_at_utc_context": item.get("published_at_utc"),
            "latest_sentiment_analyzed_at_utc_context": analyzed,
            "latest_sentiment_context_available_at_cutoff": bool(analyzed is not None and analyzed <= cutoff),
        })
    return pd.DataFrame(reports)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features", type=Path, default=ROOT / "data/processed/daily_features.csv")
    parser.add_argument("--sentiment", type=Path, default=ROOT / "data/processed/sentiment.csv")
    parser.add_argument("--models-dir", type=Path, default=ROOT / "models")
    parser.add_argument("--output", type=Path, default=ROOT / "data/processed/next_session_predictions.csv")
    parser.add_argument("--variant", choices=VARIANTS, default="price_only")
    args = parser.parse_args()
    manifest = json.loads((args.models_dir / "prediction_manifest.json").read_text(encoding="utf-8"))
    frame = forecast(
        load_features(args.features), load_stocks(), manifest, args.models_dir,
        latest_context(args.sentiment, pd.Timestamp.now(tz="UTC")), args.variant,
    )
    write_csv(frame, args.output)
    print(frame[["ticker", "currency", "forecast_date", "latest_completed_close", "predicted_next_close",
                 "predicted_change_pct", "model_type"]].to_string(index=False))


if __name__ == "__main__":
    main()
