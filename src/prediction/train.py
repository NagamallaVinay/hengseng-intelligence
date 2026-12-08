"""Tune expanding-window return models and evaluate a frozen final holdout."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import dump
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from src.ingestion.common import ROOT, write_csv
from src.prediction.evaluate import close_from_return, summarize


VARIANTS = {
    "price_only": (),
    "price_news": ("news",),
    "price_news_social": ("news", "social"),
}
PRICE_LEVELS = ["price_ma_5", "price_ma_10", "price_ma_20", "price_support_20", "price_resistance_20"]
PRICE_INDICATORS = [
    "price_return_1", "price_return_5", "price_rsi_14", "price_volatility_20",
    "price_volume_relative_20", "price_volume_change_1",
]
CANDIDATES = {
    "naive": ({},),
    "ridge": ({"alpha": 1.0}, {"alpha": 10.0}, {"alpha": 100.0}),
    "random_forest": (
        {"max_depth": 3, "min_samples_leaf": 20},
        {"max_depth": 6, "min_samples_leaf": 20},
    ),
}
ROW_FIELDS = ["trading_date", "forecast_cutoff_utc", "target_available_at_utc", "ticker", "currency",
              "close", "target_next_close", "target_next_return"]


def load_features(path):
    frame = pd.read_csv(path, dtype={"ticker": str})
    frame["trading_date"] = pd.to_datetime(frame.trading_date, format="%Y-%m-%d")
    for field in ("forecast_cutoff_utc", "target_available_at_utc"):
        frame[field] = pd.to_datetime(frame[field], format="mixed", utc=True)
    if frame.duplicated(["ticker", "trading_date"]).any() or frame.forecast_cutoff_utc.isna().any():
        raise ValueError("feature rows must have unique ticker/dates and valid forecast cutoffs")
    labeled = frame.target_next_close.notna()
    coherent = (
        frame.target_available_at_utc.gt(frame.forecast_cutoff_utc)
        & frame.target_next_close.gt(0)
        & np.isclose(frame.target_next_return, frame.target_next_close.div(frame.close).sub(1))
    )
    if (labeled & ~coherent).any():
        raise ValueError("labeled rows require a positive price, consistent return and a later availability")
    return frame.sort_values(["trading_date", "forecast_cutoff_utc", "ticker"])


def feature_matrix(rows, variant):
    # Price levels enter as ratios to the ticker's own close, allowing a pooled model.
    indicators = rows[PRICE_INDICATORS].copy()
    price_ratios = rows[PRICE_LEVELS].div(rows.close, axis=0).sub(1)
    sentiment = [
        f"{kind}_{field}"
        for kind in VARIANTS[variant]
        for field in ("sentiment_score", "positive_ratio", "negative_ratio", "scored_count", "mentions", "source_count")
    ]
    return pd.concat([rows[["ticker"]], indicators, price_ratios, rows[sentiment]], axis=1)


def eligible_rows(rows, variant):
    numeric = feature_matrix(rows, variant).drop(columns="ticker")
    ready = rows.price_features_ready.eq(True) & rows.close.gt(0) & np.isfinite(numeric).all(axis=1)
    for kind in VARIANTS[variant]:
        ready &= rows[f"{kind}_sentiment_available"].eq(True)
    return rows.loc[ready]


def periods(labeled):
    dates = pd.DatetimeIndex(labeled.trading_date.unique()).sort_values()
    if len(dates) < 60:
        raise ValueError("at least 60 labeled trading dates are needed for the chronological split")
    start_validation = len(dates) * 3 // 5
    start_test = len(dates) * 4 // 5
    validation = np.array_split(dates[start_validation:start_test], 3)
    return validation, dates[start_test:]


def window(rows, span, forecast_rows):
    """Group both exchanges by trading date and purge unavailable labels globally."""
    cutoff = forecast_rows.loc[forecast_rows.trading_date.eq(span[0]), "forecast_cutoff_utc"].min()
    training = rows.loc[rows.trading_date.lt(span[0]) & rows.target_available_at_utc.lt(cutoff)]
    holdout = rows.loc[rows.trading_date.isin(span)]
    return training, holdout, cutoff


def validation_windows(rows, spans, forecast_rows, selection_cutoff):
    folds = []
    for span in spans:
        training, holdout, cutoff = window(rows, span, forecast_rows)
        # Hyperparameter selection itself must precede every test forecast.
        holdout = holdout.loc[holdout.target_available_at_utc.lt(selection_cutoff)]
        folds.append((training, holdout, cutoff))
    return folds


def make_model(name, params, matrix):
    numeric = matrix.columns.drop("ticker").tolist()
    prep = ColumnTransformer([
        ("numeric", StandardScaler(), numeric),
        ("ticker", OneHotEncoder(handle_unknown="ignore", sparse_output=False), ["ticker"]),
    ])
    if name == "ridge":
        estimator = Ridge(**params)
    else:
        estimator = RandomForestRegressor(n_estimators=160, random_state=23, n_jobs=1, **params)
    return make_pipeline(prep, estimator)


def fit_model(name, params, rows, variant):
    if name == "naive":
        return None
    matrix = feature_matrix(rows, variant)
    model = make_model(name, params, matrix)
    return model.fit(matrix, rows.target_next_return)


def predict_returns(model, rows, variant):
    if model is None:
        return np.zeros(len(rows))
    return model.predict(feature_matrix(rows, variant))


def predictions(model, name, rows, variant):
    output = rows[ROW_FIELDS].copy()
    output["predicted_return"] = predict_returns(model, rows, variant)
    output["predicted_close"] = close_from_return(output.close, output.predicted_return)
    return output.assign(variant=variant, model=name)


def tune(variant, folds):
    scores = []
    for name, candidates in CANDIDATES.items():
        for params in candidates:
            validation = pd.concat([
                predictions(fit_model(name, params, train, variant), name, holdout, variant)
                for train, holdout, _ in folds
            ])
            macro_mape = (
                validation.predicted_close.div(validation.target_next_close).sub(1).abs()
                .groupby(validation.ticker).mean().mean() * 100
            )
            scores.append({"variant": variant, "model": name, "params": params,
                           "validation_rows": len(validation), "validation_mape_pct": float(macro_mape)})
    return sorted(scores, key=lambda row: row["validation_mape_pct"])


def run_training(frame, model_dir, output_dir, dataset_sha256):
    labeled = frame.loc[frame.target_next_close.notna()]
    price = eligible_rows(labeled, "price_only")
    validation_spans, test_span = periods(price)
    statuses = {}
    validation_scores, all_predictions, counts = [], [], []
    model_dir.mkdir(parents=True, exist_ok=True)
    for variant in VARIANTS:
        rows = eligible_rows(labeled, variant)
        final_train, test, test_cutoff = window(rows, test_span, frame)
        folds = validation_windows(rows, validation_spans, frame, test_cutoff)
        windows = [*zip((f"validation_{i}" for i in range(1, 4)), folds),
                   ("test", (final_train, test, test_cutoff))]
        for name, (train, held, cutoff) in windows:
            counts.append({
                "variant": variant, "period": name, "fit_rows": len(train), "held_rows": len(held),
                "held_start": held.trading_date.min(), "held_end": held.trading_date.max(),
                "first_cutoff_utc": cutoff, "latest_fit_label_at_utc": train.target_available_at_utc.max(),
                "latest_held_label_at_utc": held.target_available_at_utc.max(),
                "fit_dates": train.trading_date.nunique(), "held_dates": held.trading_date.nunique(),
            })
        # A pooled challenger needs independent sessions on each side of every split.
        if any(train.trading_date.nunique() < 30 or held.trading_date.nunique() < 5
               for _, (train, held, _) in windows):
            statuses[variant] = {"status": "unavailable", "eligible_labeled_rows": len(rows),
                                 "reason": "insufficient genuine aligned dates in chronological windows"}
            continue

        ranked = tune(variant, folds)
        validation_scores.extend(ranked)
        winners = {}
        for row in ranked:
            winners.setdefault(row["model"], row)
        artifacts = {}
        for name, candidate in winners.items():
            model = fit_model(name, candidate["params"], final_train, variant)
            all_predictions.append(predictions(model, name, test, variant))
            if model is not None:
                filename = f"{variant}_{name}.joblib"
                dump(model, model_dir / filename)
                artifacts[name] = filename
        statuses[variant] = {
            "status": "evaluated", "eligible_labeled_rows": len(rows),
            "selected_model": ranked[0]["model"], "model_files": artifacts,
            "model_params": {name: candidate["params"] for name, candidate in winners.items()},
            "test_fit_rows": len(final_train), "test_rows": len(test),
            "test_first_cutoff_utc": test_cutoff.isoformat(),
            "latest_fit_label_at_utc": final_train.target_available_at_utc.max().isoformat(),
        }

    if statuses["price_only"]["status"] != "evaluated":
        raise ValueError("the price variant has insufficient chronological coverage")
    results = pd.concat(all_predictions, ignore_index=True)
    write_csv(results, output_dir / "test_predictions.csv")
    write_csv(summarize(results), output_dir / "evaluation_metrics.csv")
    write_csv(pd.DataFrame(validation_scores), output_dir / "validation_scores.csv")
    write_csv(pd.DataFrame(counts), output_dir / "validation_windows.csv")
    (model_dir / "prediction_manifest.json").write_text(json.dumps({
        "dataset_sha256": dataset_sha256, "selection_metric": "validation_ticker_macro_mape",
        "variants": statuses,
    }, indent=2), encoding="utf-8")
    return statuses


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features", type=Path, default=ROOT / "data/processed/daily_features.csv")
    parser.add_argument("--models-dir", type=Path, default=ROOT / "models")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/processed")
    args = parser.parse_args()
    frame = load_features(args.features)
    statuses = run_training(frame, args.models_dir, args.output_dir, hashlib.sha256(args.features.read_bytes()).hexdigest())
    print(json.dumps(statuses, indent=2))


if __name__ == "__main__":
    main()
