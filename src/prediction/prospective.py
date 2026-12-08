"""Freeze forecast snapshots and compare them with completed exchange closes."""

import argparse
import hashlib
import json
import math
from datetime import date
from pathlib import Path
from uuid import uuid4

import pandas as pd
from exchange_calendars import get_calendar

from src.features.build_features import FINALIZATION_DELAY
from src.ingestion.common import ROOT, load_stocks, write_csv
from src.ingestion.price_ingestion import CALENDARS, completed_prices


DEFAULT_LEDGER = ROOT / "data/processed/forecast_snapshots"
REQUIRED = ("ticker", "latest_completed_date", "forecast_cutoff_utc",
            "forecast_date", "predicted_next_close", "model_type")
COMPARISON_FIELDS = [
    "snapshot_id", "frozen_at_utc", "input_data_cutoff_utc", "ticker", "forecast_date", "model_type", "timing",
    "predicted_close", "actual_close", "actual_observed_at_utc", "abs_error",
    "abs_percentage_error", "outcome_status",
]


def utc(value):
    stamp = pd.Timestamp(value)
    if pd.isna(stamp) or stamp.tzinfo is None:
        raise ValueError("forecast timestamps must include a time zone")
    return stamp.tz_convert("UTC")


def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def encode_date(value):
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(f"unsupported snapshot value: {type(value).__name__}")


def timing_for(row, frozen_at, stocks):
    calendar = get_calendar(CALENDARS[stocks[row["ticker"]]["exchange"]])
    session = pd.Timestamp(row["latest_completed_date"]).normalize()
    target = pd.Timestamp(row["forecast_date"]).normalize()
    cutoff = utc(row["forecast_cutoff_utc"])
    if not calendar.is_session(session) or target != calendar.next_session(session):
        raise ValueError("forecast target must be the immediately following exchange session")
    if cutoff != calendar.session_close(session) + FINALIZATION_DELAY:
        raise ValueError("the forecast cutoff must match the completed-session policy")
    if frozen_at < cutoff:
        return "before_forecast_cutoff_nonprospective"
    if frozen_at >= calendar.session_close(target) + FINALIZATION_DELAY:
        return "retrospective_after_target_close"
    if frozen_at >= calendar.session_open(target):
        return "after_target_open_nonprospective"
    return "prospective"


def freeze_forecasts(predictions, ledger, stocks, frozen_at):
    frozen_at = utc(frozen_at)
    if predictions.empty or not set(REQUIRED).issubset(predictions) or predictions["ticker"].duplicated().any():
        raise ValueError("one valid prediction row per ticker is required")
    values = predictions.astype(object).where(predictions.notna(), None).to_dict("records")
    rows = json.loads(json.dumps(values, default=encode_date, allow_nan=False))
    for row in rows:
        price = float(row["predicted_next_close"])
        if not math.isfinite(price) or price <= 0:
            raise ValueError("forecast close must be positive and finite")
        row["timing"] = timing_for(row, frozen_at, stocks)
    key = f"{frozen_at.strftime('%Y%m%dT%H%M%S%fZ')}-{uuid4().hex}"
    payload = {"schema": 1, "snapshot_id": key, "frozen_at_utc": frozen_at.isoformat(), "forecasts": rows}
    payload_text = canonical_json(payload)
    envelope = {"sha256": hashlib.sha256(payload_text.encode()).hexdigest(), "payload": payload}
    ledger.mkdir(parents=True, exist_ok=True)
    path = ledger / f"{key}.json"
    with path.open("x", encoding="utf-8") as handle:
        handle.write(canonical_json(envelope))
    return path, pd.Series([row["timing"] for row in rows]).value_counts().to_dict()


def read_snapshot(path):
    envelope = json.loads(path.read_text(encoding="utf-8"))
    payload = envelope["payload"]
    expected = hashlib.sha256(canonical_json(payload).encode()).hexdigest()
    if envelope["sha256"] != expected or payload["schema"] != 1 or payload["snapshot_id"] != path.stem:
        raise ValueError(f"invalid or modified snapshot: {path.name}")
    return payload


def compare_forecasts(ledger, prices_dir, stocks, checked_at):
    checked_at = utc(checked_at)
    actuals = {}
    comparisons = []
    for path in sorted(ledger.glob("*.json")):
        snapshot = read_snapshot(path)
        frozen = utc(snapshot["frozen_at_utc"])
        if frozen > checked_at:
            raise ValueError("snapshot timestamp is later than the comparison clock")
        for row in snapshot["forecasts"]:
            ticker = row["ticker"]
            timing = timing_for(row, frozen, stocks)
            if timing != row["timing"]:
                raise ValueError("snapshot timing classification does not match the exchange calendar")
            input_cutoff = utc(row["input_data_cutoff_utc"]) if row.get("input_data_cutoff_utc") else frozen
            if input_cutoff > frozen:
                raise ValueError("snapshot inputs cannot postdate the freeze")
            if ticker not in actuals:
                file = prices_dir / f"{ticker}.csv"
                if file.is_file():
                    prices = pd.read_csv(file, dtype={"ticker": str})
                    exchange = stocks[ticker]["exchange"]
                    complete = completed_prices(prices.loc[prices.ticker.eq(ticker) & prices.exchange.eq(exchange)], exchange)
                    complete["observed"] = pd.to_datetime(complete.retrieved_at_utc, format="mixed", utc=True)
                    complete["session"] = pd.to_datetime(complete.trading_date).dt.date
                    complete = complete.loc[complete.observed.le(checked_at) & complete.close.gt(0)]
                    actuals[ticker] = complete.sort_values("observed").drop_duplicates("session").set_index("session")
                else:
                    actuals[ticker] = pd.DataFrame()
            target = pd.Timestamp(row["forecast_date"]).date()
            matched = actuals[ticker]
            close, observed = None, None
            if target in matched.index:
                record = matched.loc[target]
                close, observed = float(record.close), record.observed
            predicted = float(row["predicted_next_close"])
            error = abs(predicted - close) if close is not None else None
            comparisons.append({
                "snapshot_id": snapshot["snapshot_id"], "frozen_at_utc": frozen, "ticker": ticker,
                "input_data_cutoff_utc": input_cutoff,
                "forecast_date": target, "model_type": row["model_type"], "timing": timing,
                "predicted_close": predicted, "actual_close": close, "actual_observed_at_utc": observed,
                "abs_error": error, "abs_percentage_error": 100 * error / close if close is not None else None,
                "outcome_status": "matched_completed_close" if close is not None else "awaiting_completed_close",
            })
    return pd.DataFrame(comparisons, columns=COMPARISON_FIELDS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["freeze", "compare"])
    parser.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)
    parser.add_argument("--predictions", type=Path, default=ROOT / "data/processed/next_session_predictions.csv")
    parser.add_argument("--prices-dir", type=Path, default=ROOT / "data/raw/prices")
    parser.add_argument("--output", type=Path, default=ROOT / "data/processed/prospective_comparisons.csv")
    args = parser.parse_args()
    stocks = load_stocks()
    if args.action == "freeze":
        rows = pd.read_csv(args.predictions, dtype={"ticker": str})
        path, counts = freeze_forecasts(rows, args.ledger, stocks, pd.Timestamp.now(tz="UTC"))
        print(f"Frozen: {path.name}; timing: {counts}")
    else:
        comparisons = compare_forecasts(args.ledger, args.prices_dir, stocks, pd.Timestamp.now(tz="UTC"))
        write_csv(comparisons, args.output)
        prospective = comparisons.timing.eq("prospective")
        matched = comparisons.outcome_status.eq("matched_completed_close")
        print(f"{len(comparisons)} archived rows; {int(prospective.sum())} prospective; "
              f"{int((prospective & matched).sum())} prospective outcomes matched")


if __name__ == "__main__":
    main()
