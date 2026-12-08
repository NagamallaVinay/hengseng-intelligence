"""Retrieve and cache recent stock-specific Exa news."""

import argparse
import hashlib
import http.client
import json
import re
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import pandas as pd
from dotenv import dotenv_values

from .common import ROOT, load_stocks, write_csv


FIELDS = [
    "ticker", "exchange", "published_at_utc", "retrieved_at_utc",
    "headline", "text", "source_url",
]


def canonical_url(url):
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username:
        return None
    query = [
        (key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_") and key.lower() not in {"fbclid", "gclid"}
    ]
    return urlunsplit(("https", parts.netloc.lower(), parts.path.rstrip("/") or "/", urlencode(sorted(query)), ""))


def normalize_news(results, stock, start, end, retrieved_at):
    seen = set()
    records = []
    for item in results:
        url = item.get("url") or ""
        identity = canonical_url(url)
        headline = (item.get("title") or "").strip()
        published = pd.to_datetime(item.get("publishedDate"), errors="coerce")
        if (
            not identity or identity in seen or not headline or pd.isna(published)
            or published.tzinfo is None or not start <= published <= end
        ):
            continue
        seen.add(identity)
        records.append({
            "ticker": stock["ticker"],
            "exchange": stock["exchange"],
            "published_at_utc": published.tz_convert("UTC"),
            "retrieved_at_utc": retrieved_at,
            "headline": headline,
            "text": item.get("text") or "",
            "source_url": url,
        })
    return pd.DataFrame(records, columns=FIELDS).sort_values("published_at_utc", ascending=False)


def exa_search(api_key, payload):
    if not api_key:
        raise ValueError("EXA_API_KEY is missing")
    connection = http.client.HTTPSConnection("api.exa.ai", timeout=25)
    try:
        connection.request(
            "POST", "/search", json.dumps(payload),
            {"x-api-key": api_key, "Content-Type": "application/json"},
        )
        with connection.getresponse() as response:
            if response.status != 200:
                raise RuntimeError(f"Exa HTTP {response.status}")
            return json.load(response)
    except (OSError, http.client.HTTPException, ValueError):
        raise RuntimeError("Exa request or response could not be read") from None
    finally:
        connection.close()


def fetch_news(stock, api_key, limit, cache_hours, output_dir, now=None):
    if not 1 <= limit <= 10 or not 0 <= cache_hours <= 24:
        raise ValueError("limit must be 1–10 and cache hours must be 0–24")
    end = pd.Timestamp.now(tz="UTC") if now is None else now
    start = end - pd.Timedelta(days=10)
    names = ", ".join(alias for group in stock["keywords"].values() for alias in group)
    query = f"Recent financial news about {stock['name']} ({stock['ticker']}, {stock['exchange']}). Aliases: {names}."
    payload = {
        "query": query, "type": "auto", "category": "news", "numResults": limit,
        "contents": {"text": {"maxCharacters": 4000}},
    }
    cache_key = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]
    path = output_dir / f"{stock['ticker']}-{cache_key}.csv"
    if cache_hours and path.is_file():
        age = end - pd.Timestamp(path.stat().st_mtime_ns, unit="ns", tz="UTC")
        # Filesystem and wall-clock timestamps can round in opposite directions.
        if -pd.Timedelta(seconds=1) <= age < pd.Timedelta(hours=cache_hours):
            cached = pd.read_csv(path, keep_default_na=False)
            dates = pd.to_datetime(cached["published_at_utc"], utc=True, format="mixed")
            return cached.loc[dates.between(start, end)], None, True

    payload["startPublishedDate"] = start.isoformat()
    payload["endPublishedDate"] = end.isoformat()
    response = exa_search(api_key, payload)
    retrieved_at = pd.Timestamp.now(tz="UTC") if now is None else now
    news = normalize_news(response["results"], stock, start, end, retrieved_at)
    write_csv(news, path)
    amount = (response.get("costDollars") or {}).get("total")
    cost = amount if type(amount) in (int, float) else None
    return news, cost, False


def main():
    stocks = load_stocks()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ticker", choices=stocks, required=True)
    parser.add_argument("--limit", type=int, choices=range(1, 11), default=1)
    parser.add_argument("--cache-hours", type=int, choices=range(25), default=6)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/raw/news")
    args = parser.parse_args()
    try:
        key = (dotenv_values(ROOT / ".env", interpolate=False).get("EXA_API_KEY") or "").strip()
        news, cost, cached = fetch_news(
            stocks[args.ticker], key, args.limit, args.cache_hours, args.output_dir
        )
    except Exception as exc:
        message = str(exc)
        if re.fullmatch(r"Exa HTTP \d{3}|EXA_API_KEY is missing", message):
            print(message)
        else:
            print(f"News ingestion failed ({type(exc).__name__})")
        return 1
    print(f"{args.ticker}: {len(news)} articles; {'cache hit' if cached else 'Exa HTTP 200'}")
    if not news.empty:
        print(f"Publication range UTC: {news.published_at_utc.min()} to {news.published_at_utc.max()}")
        print(f"Articles with text: {int(news.text.ne('').sum())}")
    print(f"Exa reported cost: {f'${cost:g}' if cost is not None else 'unreported or cached'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
