"""Download daily OHLCV for the configured equities."""

import argparse
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf
from exchange_calendars import get_calendar

from .common import ROOT, load_stocks, write_csv


OHLCV = ["Open", "High", "Low", "Close", "Volume"]
CALENDARS = {"HKEX": "XHKG", "KRX": "XKRX"}


def completed_prices(prices, exchange):
    """Keep rows whose original observation occurred after the session ended."""
    calendar = get_calendar(CALENDARS[exchange])
    dates = pd.to_datetime(prices["trading_date"], errors="coerce").dt.normalize()
    observed = pd.to_datetime(prices["retrieved_at_utc"], format="mixed", utc=True, errors="coerce")
    closes = dates.map(calendar.schedule["close"])
    next_midnight = (dates + pd.Timedelta(days=1)).dt.tz_localize(calendar.tz)
    return prices.loc[observed.ge(closes) & observed.ge(next_midnight)].copy()


def normalize_prices(history, stock, retrieved_at):
    if history.empty or not set(OHLCV).issubset(history.columns):
        raise ValueError("no usable OHLCV history")
    index = pd.DatetimeIndex(history.index)
    zone = ZoneInfo(stock["timezone"])
    local_index = index.tz_localize(zone) if index.tz is None else index.tz_convert(zone)
    prices = history[OHLCV].apply(pd.to_numeric, errors="coerce").copy()
    prices.columns = [name.lower() for name in OHLCV]
    prices["trading_date"] = local_index.date
    prices["bar_timestamp_utc"] = local_index.tz_convert("UTC")
    prices = (
        prices.dropna(subset=["close"])
        .sort_values("bar_timestamp_utc", kind="stable")
        .drop_duplicates("trading_date", keep="last")
        .reset_index(drop=True)
    )
    if prices.empty:
        raise ValueError("no non-missing closes")
    for field in ("ticker", "exchange", "currency", "timezone"):
        prices[field] = stock[field]
    prices["retrieved_at_utc"] = retrieved_at
    return prices


def fetch_prices(stock, months=12):
    if months < 6:
        raise ValueError("request at least six calendar months")
    ticker = yf.Ticker(stock["ticker"])
    start = (pd.Timestamp.now(tz=stock["timezone"]) - pd.DateOffset(months=months)).date()
    requested_at = pd.Timestamp.now(tz="UTC")
    history = ticker.history(
        start=start.isoformat(), interval="1d", auto_adjust=False,
        actions=False, keepna=True, timeout=15,
    )
    metadata = ticker.history_metadata
    if metadata.get("currency") and metadata["currency"] != stock["currency"]:
        raise ValueError("provider currency differs from stock configuration")
    return normalize_prices(history, stock, requested_at)


def main():
    stocks = load_stocks()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ticker", action="append", choices=stocks)
    parser.add_argument("--months", type=int, default=12)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/raw/prices")
    args = parser.parse_args()
    if args.months < 6:
        parser.error("--months must be at least 6")
    failures = 0
    for ticker in dict.fromkeys(args.ticker or stocks):
        try:
            prices = fetch_prices(stocks[ticker], args.months)
            completed = completed_prices(prices, stocks[ticker]["exchange"])
            if completed.empty:
                raise ValueError("no verified complete sessions")
            write_csv(completed, args.output_dir / f"{ticker}.csv")
        except Exception as exc:
            print(f"{ticker}: failed ({type(exc).__name__})")
            failures += 1
            continue
        first, last_completed = completed.iloc[0], completed.iloc[-1]
        latest = prices.iloc[-1]
        print(
            f"{ticker}: {len(completed)} completed bars, {first.trading_date} to "
            f"{last_completed.trading_date}; latest available close {latest.close:g} "
            f"{latest.currency} (may be provisional)"
        )
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
