"""Normalize a permitted export or ingest a bounded, approved Apify pilot."""

import argparse
import csv
import hashlib
import json
import re
import unicodedata
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd
from dotenv import dotenv_values

from .apify_client import MAX_PILOT_ITEMS, run_actor
from .common import ROOT, load_stocks, write_csv


COUNTS = ["likes", "reposts", "views", "author_followers", "replies", "shares"]
FIELDS = [
    "ticker", "exchange", "source", "post_id", "post_text",
    "published_at_utc", "collected_at_utc", *COUNTS, "source_url",
    "company_name", "actor_id", "actor_run_id", "collection_method", "permission_reference",
]
WINDOW = pd.Timedelta(days=10)


def fold(value):
    return unicodedata.normalize("NFKC", str(value)).casefold()


def search_terms(stock):
    symbol = stock["ticker"]
    code = symbol.split(".")[0]
    aliases = [term for language in stock["keywords"].values() for term in language]
    return list(dict.fromkeys([symbol, code, f"${symbol}", f"${code}", f"${int(code)}", *aliases]))


def matches_ticker(text, source_ticker, stock):
    terms = search_terms(stock)
    if source_ticker and fold(source_ticker) in {fold(term) for term in terms} | {
        str(int(stock["ticker"].split(".")[0]))
    }:
        return True
    text = fold(text)
    for term in map(fold, terms):
        if term.isdecimal():
            continue
        if term.isascii():
            if re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", text):
                return True
        elif term in text:
            return True
    return False


def timestamp_utc(value, source_timezone=None):
    if isinstance(value, (int, float)):
        return pd.NaT
    try:
        stamp = pd.Timestamp(value)
        if pd.isna(stamp) or re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(value).strip()):
            return pd.NaT
        if stamp.tzinfo is None:
            if not source_timezone:
                return pd.NaT
            stamp = stamp.tz_localize(source_timezone, ambiguous="NaT", nonexistent="NaT")
        return stamp.tz_convert("UTC")
    except (ValueError, TypeError, OverflowError):
        return pd.NaT


def count_or_missing(value):
    # Keep absent and unsupported displays distinct from a genuine zero.
    raw = str(value).strip()
    if re.fullmatch(r"[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+", raw):
        count = int(raw.replace(",", ""))
        if count < 2**63:
            return count
    return None


def normalize_posts(records, stock, config, as_of, actor_collected_at=None, *, window_end=None):
    window_end = as_of if window_end is None else window_end
    method = "apify" if actor_collected_at is not None else "authorized_export"
    fields = config["fields"]
    timezone = config.get("source_timezone")
    posts = []
    for raw in records:
        if not isinstance(raw, dict):
            continue
        row = {field: raw.get(provider_field) for field, provider_field in fields.items()}
        post_id = str(row["post_id"]).strip() if row.get("post_id") is not None else ""
        text = str(row.get("post_text") or "").strip()
        url = str(row.get("source_url") or "").strip()
        if not post_id or not text:
            continue
        if url:
            try:
                address = urlsplit(url)
                if address.scheme not in {"http", "https"} or not address.hostname or address.username is not None:
                    continue
            except ValueError:
                continue
        if not matches_ticker(text, row.get("ticker"), stock):
            continue
        published = timestamp_utc(row.get("published_at_utc"), timezone)
        collected = timestamp_utc(row.get("collected_at_utc"), timezone)
        if pd.isna(collected) and not row.get("collected_at_utc") and actor_collected_at is not None:
            collected = actor_collected_at
        if not (window_end - WINDOW <= published < window_end and published <= collected <= as_of):
            continue
        run_id = row.get("actor_run_id")
        if run_id is None and method == "authorized_export":
            run_id = config.get("actor_run_id")
        posts.append({
            "ticker": stock["ticker"], "exchange": stock["exchange"], "source": config["source"],
            "post_id": post_id, "post_text": text, "published_at_utc": published,
            "collected_at_utc": collected, "source_url": url or None,
            "company_name": stock["name"], "actor_id": config.get("actor_id") or None,
            "actor_run_id": str(run_id).strip() or None if run_id is not None else None,
            "collection_method": method, "permission_reference": config["permission_reference"],
            **{field: count_or_missing(row.get(field)) for field in COUNTS},
        })
    frame = pd.DataFrame(posts, columns=FIELDS)
    for field in COUNTS:
        frame[field] = pd.array([post[field] for post in posts], dtype="Int64")
    return (
        frame.sort_values("collected_at_utc", kind="stable")
        .drop_duplicates(["exchange", "ticker", "source", "post_id"])
        .sort_values("published_at_utc", ascending=False)
    )


def actor_input(config, stock, as_of, limit):
    terms = search_terms(stock)
    values = {
        "ticker": stock["ticker"], "code": stock["ticker"].split(".")[0],
        "codes": [stock["ticker"].split(".")[0]],
        "terms": terms, "query": " OR ".join(f'"{term}"' for term in terms),
        "window_start_utc": (as_of - WINDOW).isoformat(), "window_end_utc": as_of.isoformat(),
        "window_start_local_date": (as_of - WINDOW).tz_convert(stock["timezone"]).date().isoformat(),
        "limit": limit,
    }
    return {
        **config.get("actor_input", {}),
        **{field: values[value] for field, value in config.get("input_fields", {}).items()},
    }


def read_export(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        if path.suffix.lower() == ".csv":
            return list(csv.DictReader(handle))
        records = json.load(handle)
    if not isinstance(records, list):
        raise ValueError("JSON export must be an array")
    return records


def ingest(
    stock, config, output_dir, *, export=None, token="", approval="", max_charge=None,
    limit=25, cache_hours=6, window_end_utc=None,
):
    source = config.get("source", "")
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", source):
        raise ValueError("source must be a lowercase identifier")
    if not all(config.get("fields", {}).get(field) for field in ("post_id", "post_text", "published_at_utc")):
        raise ValueError("mandatory post field mappings are missing")
    if not config.get("permission_reference"):
        raise ValueError("document the source access and reuse permission in permission_reference")
    path = output_dir / f"{stock['ticker']}-{source}.csv"
    now = pd.Timestamp.now(tz="UTC")
    window_end = now if window_end_utc is None else timestamp_utc(window_end_utc)
    if pd.isna(window_end) or window_end > now:
        raise ValueError("the publication window end must be a time-zoned timestamp at or before collection")
    if export is not None:
        frame = normalize_posts(read_export(export), stock, config, now, window_end=window_end)
    else:
        if not 1 <= limit <= MAX_PILOT_ITEMS or not 0 <= cache_hours <= 24:
            raise ValueError("invalid pilot result limit or cache lifetime")
        if not config.get("actor_id") or not config.get("schema_reference"):
            raise ValueError("an actor ID and inspected schema reference are required")
        cache_key = hashlib.sha256(json.dumps(
            [config, stock, limit, window_end.isoformat() if window_end_utc is not None else None], sort_keys=True
        ).encode()).hexdigest()[:20]
        cache = output_dir / ".cache" / f"{stock['ticker']}-{source}-{cache_key}.csv"
        if cache_hours and cache.is_file() and (
            -pd.Timedelta(seconds=1) <= now - pd.Timestamp(cache.stat().st_mtime_ns, unit="ns", tz="UTC")
            < pd.Timedelta(hours=cache_hours)
        ):
            frame = pd.read_csv(cache, dtype={field: "Int64" for field in COUNTS} | {
                "ticker": "str", "post_id": "str", "actor_id": "str", "actor_run_id": "str",
            }, keep_default_na=False, na_values={
                field: [""] for field in ("source_url", "actor_id", "actor_run_id")
            })
            times = pd.to_datetime(frame.published_at_utc, utc=True, format="mixed")
            frame = frame.loc[times.between(window_end - WINDOW, window_end, inclusive="left")]
        else:
            if max_charge is None:
                raise ValueError("a supervisor-approved charge cap is required on cache miss")
            records = run_actor(
                token, config["actor_id"], actor_input(config, stock, window_end, limit),
                limit=limit, max_charge=max_charge, approval=approval,
            )
            collected = pd.Timestamp.now(tz="UTC")
            frame = normalize_posts(records, stock, config, collected, collected, window_end=window_end)
            write_csv(frame, cache)
    write_csv(frame, path)
    return frame


def main():
    stocks = load_stocks()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ticker", choices=stocks, required=True)
    parser.add_argument("--source-config", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--export", type=Path)
    mode.add_argument("--run-actor", action="store_true")
    parser.add_argument("--approval-reference", default="")
    parser.add_argument("--max-charge-usd", type=Decimal)
    parser.add_argument("--limit", type=int, default=25)
    parser.add_argument("--cache-hours", type=int, default=6)
    parser.add_argument("--window-end-utc", help="Exclusive UTC publication bound for a fixed ten-day window.")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/raw/social")
    args = parser.parse_args()
    try:
        config = json.loads(args.source_config.read_text(encoding="utf-8"))
        token = (dotenv_values(ROOT / ".env", interpolate=False).get("APIFY_TOKEN") or "") if args.run_actor else ""
        frame = ingest(
            stocks[args.ticker], config, args.output_dir, export=args.export, token=token,
            approval=args.approval_reference, max_charge=args.max_charge_usd,
            limit=args.limit, cache_hours=args.cache_hours, window_end_utc=args.window_end_utc,
        )
    except (ValueError, RuntimeError, OSError, KeyError) as exc:
        print(f"Social ingestion failed ({type(exc).__name__}). Check source configuration or Apify Console.")
        return 1
    print(f"{args.ticker}: {len(frame)} normalized social posts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
