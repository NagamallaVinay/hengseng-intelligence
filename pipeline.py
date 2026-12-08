"""Run the local pipeline, with opt-in and separately bounded provider calls."""

import argparse
import hashlib
import json
from decimal import Decimal
from pathlib import Path

import pandas as pd
from dotenv import dotenv_values

from src.features.build_features import build_dataset
from src.ingestion.common import ROOT, load_stocks, write_csv
from src.ingestion.news_ingestion import fetch_news
from src.ingestion.price_ingestion import completed_prices, fetch_prices
from src.ingestion.social_ingestion import ingest
from src.prediction.predict import forecast, latest_context
from src.prediction.prospective import freeze_forecasts
from src.prediction.train import load_features, run_training
from src.sentiment.analyzer import OUTPUT, analyze, load_documents


EXA_AUTO_SEARCH_ESTIMATE = Decimal("0.007")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--offline", action="store_true", help="Reuse saved artifacts. This is the default.")
    mode.add_argument("--online", action="store_true", help="Allow only the explicitly requested provider stages.")
    parser.add_argument("--approval-reference", default="")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--models-dir", type=Path, default=ROOT / "models")
    parser.add_argument("--ticker", action="append", choices=list(load_stocks()), help="Limit online price/news stages.")
    parser.add_argument("--refresh-prices", action="store_true")
    parser.add_argument("--collect-news", action="store_true")
    parser.add_argument("--news-limit", type=int, choices=range(1, 11), default=2)
    parser.add_argument("--news-budget-usd", type=Decimal)
    parser.add_argument("--social-config", type=Path)
    parser.add_argument("--social-max-charge-usd", type=Decimal)
    parser.add_argument("--social-export", type=Path, help="Normalize a permitted local export instead of running an actor.")
    parser.add_argument("--gemini-requests", type=int, choices=range(0, 4), default=0)
    parser.add_argument("--gemini-free-tier-confirmed", action="store_true")
    parser.add_argument("--gemini-allowlist", type=Path, help="JSON array of approved [ticker, source_type, source, record_id] keys.")
    parser.add_argument("--freeze-forecasts", action="store_true")
    args = parser.parse_args(argv)
    social_actor = args.social_config is not None and args.social_export is None
    external = args.refresh_prices or args.collect_news or args.gemini_requests or social_actor
    if (external and not args.online) or (args.online and not args.approval_reference.strip()):
        parser.error("external stages require --online and an explicit --approval-reference")
    if args.collect_news and (
        args.news_budget_usd is None or not args.news_budget_usd.is_finite()
        or args.news_budget_usd < EXA_AUTO_SEARCH_ESTIMATE
    ):
        parser.error("news collection requires an approved --news-budget-usd")
    if args.gemini_requests and not args.gemini_free_tier_confirmed:
        parser.error("Gemini requires verified free-tier capacity and --gemini-free-tier-confirmed")
    if args.social_export and args.social_config is None:
        parser.error("a social export requires --social-config")
    if args.social_config and (not args.ticker or len(args.ticker) != 1):
        parser.error("social ingestion requires exactly one explicit --ticker")
    if social_actor and args.social_max_charge_usd is None:
        parser.error("a social actor requires --social-max-charge-usd approved by the supervisor")
    if args.output_dir is None:
        args.output_dir = args.data_dir / "processed"
    return args


def write_report(output, coverage, statuses, forecasts, spent, gemini_attempts, approvals):
    metrics = pd.read_csv(output / "evaluation_metrics.csv")
    aggregate = metrics.loc[metrics.scope.eq("ticker_macro") & metrics.variant.eq("price_only")]
    lines = [
        "# Pipeline report", "",
        f"- {len(forecasts)} forecasts from saved completed-session prices.",
        f"- {int(coverage.news_ingested_items.sum())} ticker-linked news records and "
        f"{int(coverage.social_ingested_items.sum())} ticker-linked social records.",
        f"- {int(coverage.labeled_news_rows.sum())} labeled news rows and "
        f"{int(coverage.labeled_social_rows.sum())} labeled social rows.",
        f"- Selected price forecast rule is `{statuses['price_only']['selected_model']}`.",
        f"- Exa reported ${spent} in this run. Gemini made {gemini_attempts} inference attempts.",
        f"- External stages {'were enabled under an explicit approval reference' if approvals else 'were disabled'}.",
        "", "## Held-out price results", "",
    ]
    for row in aggregate.itertuples():
        lines.append(f"- `{row.model}` on {row.rows} rows had {row.mape_pct:.3f}% macro MAPE "
                     f"and {row.direction_accuracy_pct:.2f}% three-way directional accuracy.")
    for variant in ("price_news", "price_news_social"):
        status = statuses[variant]
        lines.append(f"- `{variant}` is {status['status']} with {status['eligible_labeled_rows']} eligible labeled rows.")
    lines.extend(["", "See the adjacent evaluation, coverage, and next-session prediction CSVs."])
    (output / "pipeline_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(args):
    stocks = load_stocks()
    requested = list(dict.fromkeys(args.ticker or stocks))
    output = args.output_dir
    prices_dir, news_dir, social_dir = (args.data_dir / "raw" / name for name in ("prices", "news", "social"))
    needs_keys = args.collect_news or args.gemini_requests or (args.social_config and args.social_export is None)
    settings = dotenv_values(ROOT / ".env", interpolate=False) if needs_keys else {}
    spent = Decimal("0.000")
    if args.refresh_prices:
        for ticker in requested:
            current = completed_prices(fetch_prices(stocks[ticker]), stocks[ticker]["exchange"])
            if current.empty:
                raise RuntimeError(f"{ticker} has no eligible completed prices")
            write_csv(current, prices_dir / f"{ticker}.csv")
    if args.collect_news:
        reserved = Decimal(0)
        for ticker in requested:
            # Reserve per request, including the possibility that the provider omits reporting cost.
            if reserved + EXA_AUTO_SEARCH_ESTIMATE > args.news_budget_usd:
                print("Stopping news collection at the approved budget.")
                break
            _, cost, cached = fetch_news(stocks[ticker], settings.get("EXA_API_KEY") or "",
                                         args.news_limit, 24, news_dir)
            if not cached:
                if cost is None:
                    raise RuntimeError("Exa did not report usage. Check the provider before retrying.")
                paid = Decimal(str(cost))
                reserved += max(EXA_AUTO_SEARCH_ESTIMATE, paid)
                spent += paid
    if args.social_config:
        config = json.loads(args.social_config.read_text(encoding="utf-8"))
        ingest(stocks[requested[0]], config, social_dir, export=args.social_export,
               token=settings.get("APIFY_TOKEN") or "", approval=args.approval_reference,
               max_charge=args.social_max_charge_usd)

    documents = load_documents(news_dir, social_dir)
    score_source = args.data_dir / "processed" / "sentiment.csv"
    cache = args.data_dir / "processed" / "sentiment_cache.sqlite3"
    approved = documents
    if args.gemini_requests and args.gemini_allowlist:
        keys = {tuple(item) for item in json.loads(args.gemini_allowlist.read_text(encoding="utf-8"))}
        approved = [item for item in documents if tuple(
            item[field] for field in ("ticker", "source_type", "source", "record_id")
        ) in keys]
    cached, attempts, status = analyze(
        approved, cache,
        key=settings.get("GEMINI_API_KEY") or "", batch_size=5,
        max_requests=args.gemini_requests, retries=0,
    )
    if attempts and status != 200:
        print(f"Gemini returned HTTP {status}. Continuing with available validated scores.")
    if approved is not documents:
        cached, _, _ = analyze(documents, cache)
    previous = pd.read_csv(score_source, dtype={"ticker": str}) if score_source.is_file() else pd.DataFrame(columns=OUTPUT)
    scores = pd.concat([previous, cached], ignore_index=True)
    scores["analyzed_at_utc"] = pd.to_datetime(scores["analyzed_at_utc"], utc=True, format="mixed", errors="coerce")
    scores = scores.sort_values("analyzed_at_utc").drop_duplicates(
        ["ticker", "source_type", "source", "record_id"]
    )
    write_csv(scores, output / "sentiment.csv")
    coverage = build_dataset(prices_dir, news_dir, social_dir, output)
    features_path = output / "daily_features.csv"
    frame = load_features(features_path)
    statuses = run_training(frame, args.models_dir, output, hashlib.sha256(features_path.read_bytes()).hexdigest())
    forecasts = forecast(frame, stocks, {"variants": statuses}, args.models_dir,
                         latest_context(output / "sentiment.csv", pd.Timestamp.now(tz="UTC")), "price_only")
    write_csv(forecasts, output / "next_session_predictions.csv")
    if args.freeze_forecasts:
        path, timing = freeze_forecasts(forecasts, output / "forecast_snapshots", stocks, pd.Timestamp.now(tz="UTC"))
        print(f"Frozen {path.name}; timing: {timing}")
    write_report(output, coverage, statuses, forecasts, spent, attempts, args.online)
    print(f"Pipeline finished with {len(forecasts)} forecasts. Report: {output / 'pipeline_report.md'}")


def main():
    args = parse_args()
    try:
        run(args)
    except (OSError, KeyError, ValueError, RuntimeError) as exc:
        print(f"Pipeline stopped ({type(exc).__name__}). Inspect the local inputs or provider status before retrying.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
