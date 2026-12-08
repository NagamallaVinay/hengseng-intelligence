"""Render a local, self-contained HTML report from verified saved artifacts."""

import argparse
from html import escape
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.io as pio

from app import BLUE, GOLD, GRAY, GREEN, RED, MODELS, ranking_frame, snapshot
from src.ingestion.common import ROOT, load_stocks


CSS = """
*{box-sizing:border-box}
body{margin:0;background:#0b111a;color:#e3ebf6;font:15px/1.55 system-ui,sans-serif}
main{width:min(1320px,94vw);margin:0 auto;padding:3rem 0}
header{padding:2.3rem 2.6rem;background:#13243a;border:1px solid #2b415b;border-radius:16px}
h1{font-size:clamp(2.1rem,5vw,3.4rem);line-height:1.04;margin:.25em 0;letter-spacing:-.055em}
h2{margin:2.1rem 0 .6rem;letter-spacing:-.035em}
h3{margin:0 0 .6rem}
p{margin:.45rem 0;color:#b6c6d9}
.kicker{color:#66e3bc;font-size:.82rem;letter-spacing:.09em;text-transform:uppercase}
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:12px;margin:16px 0}
.metric,.panel{padding:16px;border:1px solid #26384d;border-radius:11px;background:#121e2b}
.metric strong{display:block;color:#f2f8ff;font-size:1.65rem;font-variant-numeric:tabular-nums}
.metric span{color:#b6c6d9}
.grid{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:14px}
.scroll{overflow-x:auto;margin:0 0 1.5rem}
table{border-collapse:collapse;width:100%;white-space:nowrap;font-variant-numeric:tabular-nums;background:#101a27}
th,td{text-align:left;padding:.65rem .8rem;border-bottom:1px solid #26384d}
th{background:#18283a;color:#c8d8ea}
.positive{color:#66e3bc}.negative{color:#fa8295}.neutral,.unavailable{color:#a5b2c6}
li{margin:.45rem 0;color:#b6c6d9}
@media(max-width:880px){.grid{grid-template-columns:1fr}header{padding:1.45rem}}
"""


def text(value, precision=2):
    if pd.isna(value):
        return "Unavailable"
    if isinstance(value, float):
        return f"{value:,.{precision}f}"
    return escape(str(value))


def grid_table(headers, records):
    heading = "".join(f"<th scope='col'>{escape(name)}</th>" for name in headers)
    body = "".join("<tr>" + "".join(f"<td>{entry}</td>" for entry in row) + "</tr>" for row in records)
    if not body:
        body = f"<tr><td colspan='{len(headers)}'>Unavailable</td></tr>"
    return f"<div class='scroll'><table><thead><tr>{heading}</tr></thead><tbody>{body}</tbody></table></div>"


def ranked_tables(data, stocks):
    ranked = ranking_frame(data, stocks).sort_values(
        ["social_mentions", "news_sentiment_score", "ticker"], ascending=[False, False, True]
    )
    forecasts = data["forecasts"].drop_duplicates("ticker").set_index("ticker")
    tables = []
    for exchange in ("HKEX", "KRX"):
        cells = []
        for row in ranked.loc[ranked.exchange.eq(exchange)].itertuples(index=False):
            target = forecasts.at[row.ticker, "forecast_date"] if row.ticker in forecasts.index and "forecast_date" in forecasts else None
            news = f"<span class='{row.news_status.lower()}'>{text(row.news_status)}"
            if pd.notna(row.news_sentiment_score):
                news += f" · {row.news_sentiment_score:+.2f}"
            news += "</span>"
            social = f"<span class='{row.social_status.lower()}'>{text(row.social_status)}"
            if pd.notna(row.social_sentiment_score):
                social += f" · {row.social_sentiment_score:+.2f}"
            social += "</span>"
            cells.append([text(row.ticker), text(row.name), text(row.currency), text(row.close), news,
                          text(row.news_direction), social, text(row.social_mentions), text(target),
                          text(row.predicted_next_close), text(row.predicted_change_pct), text(row.predicted_direction),
                          "Prospectively frozen" if pd.notna(row.frozen_at_utc) else "Not prospectively frozen",
                          text(row.support), text(row.resistance), text(row.position)])
        tables.append(f"<h3>{exchange}</h3>" + grid_table(
            ["Ticker", "Asset", "Currency", "Completed close", "News score", "News direction", "Social score",
             "Saved social posts", "Target session", "Forecast close", "Change (%)", "Forecast direction",
             "Validation timing", "Support", "Resistance", "Explicit position"], cells))
    return "".join(tables)


def build_report(data, stocks):
    prices = data["prices"].sort_values("trading_date").groupby("ticker", sort=False).tail(30).copy()
    prices["indexed_close"] = prices.close.div(prices.groupby("ticker").close.transform("first")).mul(100)
    aggregate = data["metrics"].loc[data["metrics"].scope.eq("ticker_macro") & data["metrics"].variant.eq("price_only")].copy()
    aggregate["name"] = aggregate.model.map(MODELS)
    figures = [
        px.line(prices, x="trading_date", y="indexed_close", color="ticker",
                labels={"trading_date": "Trading date", "indexed_close": "Indexed close (start = 100)",
                        "ticker": "Ticker"}, color_discrete_sequence=[GREEN, BLUE, GOLD, RED, GRAY]),
        px.bar(aggregate, x="name", y="mape_pct", color="name", text_auto=".3f",
               labels={"name": "Model", "mape_pct": "Holdout macro MAPE (%)"},
               color_discrete_sequence=[GREEN, BLUE, GOLD]),
    ]
    charts = []
    for index, fig in enumerate(figures):
        fig.update_layout(template="plotly_dark", height=350, paper_bgcolor="#121e2b", plot_bgcolor="#101a27",
                          margin={"l": 48, "r": 12, "t": 22, "b": 38}, showlegend=index == 0,
                          legend={"orientation": "h", "y": -.25})
        charts.append(pio.to_html(fig, full_html=False, include_plotlyjs=index == 0, config={"displaylogo": False}))
    records = [
        [text(row.name), text(row.rows), text(row.mae_pct_of_prior_close, 3), text(row.rmse_pct_of_prior_close, 3),
         text(row.mape_pct, 3), text(row.direction_accuracy_pct, 2), text(row.mape_delta_vs_naive_pp, 3)]
        for row in aggregate.itertuples()
    ]
    metrics = [("Tracked stocks", len(stocks)), ("Saved news articles", data["news"].article_id.nunique()),
               ("Scored articles", int(data["scores"].source_type.eq("news").sum())),
               ("Saved social posts", len(data["social"]))]
    cards = "".join(f"<div class='metric'><strong>{value}</strong><span>{label}</span></div>" for label, value in metrics)
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>HengSeng Intelligence | Final visual report</title><style>{CSS}</style><main>
<header><div class="kicker">HKEX &amp; KRX research snapshot</div>
<h1>HengSeng Intelligence</h1><p>AI-Powered Stock Sentiment &amp; Price Analytics</p></header>
<div class="metrics">{cards}</div>
<h2>Market overview and holdout validation</h2><div class="grid">
<section class="panel"><h3>Completed close, last 30 saved sessions</h3>{charts[0]}</section>
<section class="panel"><h3>Price-only model comparison</h3>{charts[1]}</section>
</div>
<h2>Exchange rankings</h2>
<p>Ranks use saved social mentions, then news score. Unavailable means no scored observations. Neutral is an observed score.</p>
{ranked_tables(data, stocks)}
<h2>Evaluation details</h2>
{grid_table(["Model", "Holdout rows", "MAE (% prior close)", "RMSE (% prior close)", "MAPE (%)",
             "Direction accuracy (%)", "MAPE vs prior close (pp)"], records)}
<h2>Limits on interpretation</h2><ul>
<li>Forecasts use the selected prior-close baseline and no sentiment inputs. News direction is displayed as context.</li>
<li>No genuine social data were collected. Two permitted social sources per exchange remain outstanding.</li>
<li>Held-out price evaluation is historical. It does not establish prospective accuracy or validate the experimental news sensitivity.</li>
<li>Aggregate errors use normalized price units. See local evaluation CSVs for local-currency errors by ticker.</li>
<li>Source price, news and score datasets are retained locally. This report does not include article text.</li>
</ul></main></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "reports/final_visual_report.html")
    args = parser.parse_args()
    stocks = load_stocks()
    data = snapshot(ROOT / "data", ROOT / "models", stocks)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(build_report(data, stocks), encoding="utf-8")
    print(f"Created {args.output}")


if __name__ == "__main__":
    main()
