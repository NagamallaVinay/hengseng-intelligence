"""Prepare a prospective forecast from checked post-close Yahoo snapshots."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf
from exchange_calendars import get_calendar

from src.features.build_features import FINALIZATION_DELAY, features_from_completed_bars
from src.ingestion.common import ROOT, load_stocks, write_csv
from src.ingestion.price_ingestion import CALENDARS, completed_prices, normalize_prices
from src.prediction.predict import forecast, latest_context
from src.prediction.prospective import freeze_forecasts, timing_for


def verify_close(bars, metadata, stock, session, requested_at):
    calendar = get_calendar(CALENDARS[stock["exchange"]])
    scheduled_close = calendar.session_close(session)
    if requested_at < scheduled_close + FINALIZATION_DELAY:
        raise ValueError("session finalization cutoff has not passed")
    quote_time = pd.to_datetime(metadata.get("regularMarketTime"), unit="s", utc=True, errors="coerce")
    next_session = calendar.next_session(session)
    if pd.isna(quote_time) or not scheduled_close <= quote_time <= requested_at:
        raise ValueError("provider quote did not reach the session close")
    if requested_at >= calendar.session_open(next_session):
        raise ValueError("the target session has already opened")
    if metadata.get("currency") != stock["currency"]:
        raise ValueError("provider currency is missing or inconsistent")
    final = bars.loc[bars.trading_date.eq(pd.Timestamp(session).date())].copy()
    quote_close = pd.to_numeric(metadata.get("regularMarketPrice"), errors="coerce")
    if pd.isna(quote_close) or len(final) != 1 or not np.isclose(final.close.iloc[0], quote_close, rtol=1e-6):
        raise ValueError("daily bar and regular-session quote disagree")
    final["provider_quote_at_utc"] = quote_time
    final["verification"] = "post_cutoff_yahoo_bar_and_regular_quote"
    return final


def extract(stock, session):
    ticker = yf.Ticker(stock["ticker"])
    requested_at = pd.Timestamp.now(tz="UTC")
    history = ticker.history(start=session.date().isoformat(), interval="1d",
                             auto_adjust=False, actions=False, timeout=15)
    bars = normalize_prices(history, stock, requested_at)
    return verify_close(bars, ticker.history_metadata, stock, session, requested_at)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", required=True, type=pd.Timestamp)
    parser.add_argument("--approval-reference", required=True)
    stocks = load_stocks()
    parser.add_argument("--ticker", action="append", choices=list(stocks))
    args = parser.parse_args()
    if not args.approval_reference.strip() or args.session != args.session.normalize() or args.session.tzinfo:
        parser.error("provide approval and a local trading date in YYYY-MM-DD format")
    requested = {ticker: stocks[ticker] for ticker in dict.fromkeys(args.ticker or stocks)}
    calendars = [get_calendar(name) for name in CALENDARS.values()]
    now = pd.Timestamp.now(tz="UTC")
    if any(not calendar.is_session(args.session) for calendar in calendars):
        parser.error("the requested date must be a session for both exchanges")
    if any(now < calendar.session_close(args.session) + FINALIZATION_DELAY for calendar in calendars):
        parser.error("wait until both exchanges have passed their closing cutoffs")
    if any(now >= calendar.session_open(calendar.next_session(args.session)) for calendar in calendars):
        parser.error("a target session has already opened")
    manifest = json.loads((ROOT / "models/prediction_manifest.json").read_text(encoding="utf-8"))
    if manifest["variants"]["price_only"]["selected_model"] != "naive":
        parser.error("closing snapshot is restricted to the selected prior-close baseline")
    output = ROOT / "data/processed"
    raw_prices = ROOT / "data/raw/prices"
    observed_prices, feature_rows, verified = [], [], {}
    for ticker, stock in requested.items():
        try:
            final = extract(stock, args.session)
            previous = completed_prices(pd.read_csv(raw_prices / f"{ticker}.csv"), stock["exchange"])
            history = pd.concat([previous, final], ignore_index=True)
            daily = features_from_completed_bars(history, stock).tail(1).copy()
            daily["price_features_ready"] = daily.filter(regex="^price_").notna().all(axis=1)
        except (ValueError, OSError, KeyError) as exc:
            print(f"{ticker}: ineligible ({exc if type(exc) is ValueError else type(exc).__name__})")
            continue
        print(f"{ticker}: verified closing bar {final.close.iloc[0]:g} {stock['currency']}; "
              f"provider timestamp {final.provider_quote_at_utc.iloc[0]}")
        observed_prices.append(final)
        feature_rows.append(daily)
        verified[ticker] = stock
    if not verified:
        print("No verified closes; no prospective forecasts were frozen.")
        return 1
    now = pd.Timestamp.now(tz="UTC")
    predictions = forecast(pd.concat(feature_rows), verified, manifest, ROOT / "models",
                           latest_context(output / "sentiment.csv", now), "price_only")
    predictions["sentiment_inputs_used"] = "none"
    frozen_at = pd.Timestamp.now(tz="UTC")
    # The scheduled cutoff establishes session eligibility. Observation can occur later.
    # Use the actual freeze as the conservative upper bound on inputs consumed.
    predictions["input_data_cutoff_utc"] = frozen_at
    records = predictions.to_dict("records")
    if any(timing_for(row, frozen_at, verified) != "prospective" for row in records):
        print("Forecast window elapsed; no prospective forecasts were frozen.")
        return 1
    path, counts = freeze_forecasts(predictions, output / "forecast_snapshots", verified, frozen_at)
    closing_file = ROOT / "data/raw/closing_snapshots" / f"{args.session.date()}.csv"
    published_file = output / "upcoming_session_predictions.csv"
    for file, current, identifiers in (
        (closing_file, pd.concat(observed_prices), ["ticker", "trading_date"]),
        (published_file, predictions.assign(frozen_at_utc=frozen_at), ["ticker", "forecast_date"]),
    ):
        if file.is_file():
            previous = pd.read_csv(file, dtype={"ticker": str})
            current = pd.concat([previous, current], ignore_index=True)
            current[identifiers[1]] = pd.to_datetime(current[identifiers[1]], format="mixed").dt.strftime("%Y-%m-%d")
            current = current.drop_duplicates(identifiers, keep="first")
        write_csv(current, file)
    print(f"Frozen {path.name}; timing {counts}; verified {len(verified)}/{len(requested)} requested stocks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
