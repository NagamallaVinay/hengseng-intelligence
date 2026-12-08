"""HengSeng Intelligence, an offline dashboard for saved research outputs."""

import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from src.ingestion.common import ROOT, load_stocks
from src.ingestion.news_ingestion import canonical_url
from src.prediction.predict import forecast, latest_context
from src.prediction.train import load_features


GREEN, RED, GRAY = "#66e3bc", "#fa8295", "#a5b2c6"
BLUE, GOLD = "#83b6ff", "#ffc783"
COLORS = {"positive": GREEN, "negative": RED, "neutral": GRAY}
MODELS = {"naive": "Prior-close baseline", "ridge": "Ridge", "random_forest": "Random Forest"}
PAGES = ["Market overview", "Stock rankings", "Stock analysis", "Sentiment analytics",
         "Model performance", "Data source status"]
FILES = {
    "prices": "daily_features.csv", "forecasts": "next_session_predictions.csv",
    "scores": "sentiment.csv", "metrics": "evaluation_metrics.csv",
    "tests": "test_predictions.csv", "coverage": "feature_coverage.csv",
    "validation": "validation_scores.csv",
}
REQUIRED = {
    "prices": ("ticker", "trading_date", "open", "high", "low", "close", "volume"),
    "forecasts": ("ticker", "predicted_next_close"),
    "scores": ("ticker", "record_id", "source_type", "published_at_utc", "analyzed_at_utc",
               "sentiment_label", "sentiment_score", "direction", "position"),
    "metrics": ("ticker", "scope", "variant", "model", "mape_pct"),
    "tests": ("ticker", "variant", "model", "trading_date", "target_available_at_utc",
              "target_next_close", "predicted_close"),
    "coverage": ("ticker", "labeled_news_rows", "labeled_social_rows"),
    "validation": ("model", "variant", "validation_mape_pct"),
}
STYLE = """
<style>
[data-testid="stMainBlockContainer"] {max-width: 1480px; padding-top: 3rem;}
[data-testid="stSidebar"] {border-right:1px solid #26374c;}
.hs-hero {padding:clamp(1.35rem,4vw,3rem); margin-bottom:.9rem; border:1px solid #273a50;
  border-radius:18px; background:linear-gradient(118deg,#13243a 0%,#101e2d 62%,#15332e 100%);}
.hs-hero h1 {font-size:clamp(2rem,5vw,3.65rem); letter-spacing:-.07em;
  line-height:1.08; margin:0; padding:0; color:#f2f7fc;}
.hs-hero p {color:#b9cbe0; font-size:clamp(.92rem,2vw,1.13rem); margin:.7rem 0 0;}
[data-testid="stMetricValue"] {font-variant-numeric:tabular-nums; letter-spacing:-.04em;}
[data-testid="stMetricLabel"] {color:#acbed2;}
[data-testid="stDataFrame"] {border-radius:10px; overflow:hidden;}
@media(max-width:700px) {
  [data-testid="stMainBlockContainer"] {padding-top:2rem;}
  [data-testid="stHorizontalBlock"] {flex-wrap:wrap;}
  [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {min-width:min(100%,230px); flex:1 1 230px;}
}
</style>
"""


def file_stamp(path):
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return None


@st.cache_data(show_spinner=False)
def csv_snapshot(path, revision, required=()):
    if revision is None:
        return pd.DataFrame(columns=required)
    try:
        data = pd.read_csv(path, dtype={"ticker": str, "post_id": str})
    except (OSError, UnicodeError, ValueError):
        return pd.DataFrame(columns=required)
    return data if set(required).issubset(data) else pd.DataFrame(columns=required)


def load_csv(path, required=()):
    return csv_snapshot(path, file_stamp(path), required)


@st.cache_data(show_spinner=False)
def model_manifest(path, revision):
    try:
        value = json.loads(path.read_text(encoding="utf-8")) if revision is not None else {}
        return value if isinstance(value, dict) and isinstance(value.get("variants", {}), dict) else {}
    except (OSError, ValueError):
        return {}


@st.cache_data(show_spinner=False)
def raw_snapshot(files, required):
    frames = [csv_snapshot(path, revision, required) for path, revision in files]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=required)


def raw_files(folder, fields):
    paths = tuple((path, file_stamp(path)) for path in sorted(folder.glob("*.csv")))
    return raw_snapshot(paths, fields)


def safe_article_url(value):
    return canonical_url(value) if isinstance(value, str) else None


def deduplicate_news(news):
    articles = news.assign(article_id=news.source_url.map(safe_article_url))
    return (
        articles.dropna(subset=["article_id"])
        .sort_values("retrieved_at_utc", kind="stable")
        .drop_duplicates(["ticker", "article_id"])
    )


def scoped(frame, ticker):
    return frame.loc[frame.ticker.eq(ticker)] if "ticker" in frame else frame.iloc[:0]


def latest_rows(frame, column):
    if frame.empty or column not in frame:
        return frame.iloc[:0]
    ordered = frame.assign(_time=pd.to_datetime(frame[column], format="mixed", utc=True, errors="coerce"))
    return ordered.dropna(subset=["_time"]).sort_values("_time").drop_duplicates("ticker", keep="last")


def timestamp(value):
    when = pd.to_datetime(value, utc=True, errors="coerce")
    return when.strftime("%d %b %Y · %H:%M UTC") if pd.notna(when) else "Unavailable"


def number(value, digits=2):
    return f"{value:,.{digits}f}" if pd.notna(value) else "Unavailable"


def sentiment_status(score, label):
    if pd.isna(score) or label not in COLORS:
        return "Unavailable"
    return label.capitalize()


def source_scores(data, kind):
    scores = data["scores"]
    return scores.loc[scores.source_type.eq(kind) & scores.sentiment_label.isin(COLORS)
                      & scores.sentiment_score.notna()]


def last_value(frame, field):
    if field not in frame or frame.empty:
        return pd.NaT
    return pd.to_datetime(frame[field], utc=True, format="mixed", errors="coerce").max()


def plot(fig, height=340):
    fig.update_layout(
        template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="#101a27",
        font={"color": "#c5d1e2", "family": "Arial, sans-serif"}, height=height,
        margin={"l": 10, "r": 12, "t": 20, "b": 14}, legend={"orientation": "h", "y": 1.08},
    )
    fig.update_xaxes(gridcolor="#223146", zerolinecolor="#344359")
    fig.update_yaxes(gridcolor="#223146", zerolinecolor="#344359")
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False, "responsive": True})


def metrics(cards):
    for column, (label, value) in zip(st.columns(len(cards)), cards):
        column.metric(label, value, border=True)


def table(frame, labels=None, **options):
    if frame.empty:
        st.info("No saved records are available for this view.")
    else:
        st.dataframe(frame.rename(columns=labels or {}), hide_index=True, width="stretch", **options)


def market_overview(data, stocks):
    st.subheader("Market overview")
    prices, news, social = (data[key] for key in ("prices", "news", "social"))
    scored_tickers = pd.concat([source_scores(data, "news"), source_scores(data, "social")]).ticker.nunique()
    latest = last_value(prices, "trading_date")
    metrics([
        ("Tracked stocks", len(stocks)), ("Exchanges", len({stock["exchange"] for stock in stocks.values()})),
        ("News articles", news.article_id.nunique()), ("Social posts", len(social)),
    ])
    metrics([
        ("Stocks with sentiment", f"{scored_tickers} / {len(stocks)}"),
        ("Latest completed session", latest.strftime("%d %b %Y") if pd.notna(latest) else "Unavailable"),
        ("Labeled news rows", int(data["coverage"]["labeled_news_rows"].sum())),
        ("Labeled social rows", int(data["coverage"]["labeled_social_rows"].sum())),
    ])
    left, right = st.columns([2, 1])
    with left:
        st.markdown("#### Market movement")
        if prices.empty:
            st.info("Completed price history is unavailable.")
        else:
            chart = prices.sort_values("trading_date").groupby("ticker", sort=False).tail(35).copy()
            chart["Indexed close"] = chart.close.div(chart.groupby("ticker").close.transform("first")).mul(100)
            fig = px.line(chart, x="trading_date", y="Indexed close", color="ticker",
                          color_discrete_sequence=[GREEN, BLUE, GOLD, RED, "#bb9bfa", "#cce68a"],
                          labels={"trading_date": "Trading date", "ticker": "Ticker"})
            plot(fig)
            st.caption("Last 35 saved sessions per ticker, indexed to 100 at each series’ first displayed close.")
    with right:
        st.markdown("#### Saved data freshness")
        for label, frame, field in (
            ("Price snapshot", prices, "retrieved_at_utc"), ("News retrieval", news, "retrieved_at_utc"),
            ("Social collection", social, "collected_at_utc"), ("Sentiment scoring", data["scores"], "analyzed_at_utc"),
        ):
            st.markdown(f"**{label}**")
            st.caption(timestamp(last_value(frame, field)))
        st.caption("The dashboard reads local artifacts. These timestamps describe saved data.")


def ranking_frame(data, stocks):
    rows = pd.DataFrame(stocks.values())[["ticker", "name", "exchange", "currency"]]
    prices = latest_rows(data["prices"], "trading_date").reindex(columns=["ticker", "close"])
    rows = rows.merge(prices, on="ticker", how="left")
    forecasts = data["forecasts"].reindex(columns=[
        "ticker", "predicted_next_close", "predicted_change_pct", "predicted_direction", "support", "resistance",
        "forecast_date", "frozen_at_utc",
    ]).drop_duplicates("ticker")
    rows = rows.merge(forecasts, on="ticker", how="left")
    for kind in ("news", "social"):
        scores = latest_rows(source_scores(data, kind), "published_at_utc")
        scores = scores.reindex(columns=["ticker", "sentiment_score", "sentiment_label", "direction"])
        rows = rows.merge(scores.rename(columns={name: f"{kind}_{name}" for name in scores if name != "ticker"}),
                          on="ticker", how="left")
        rows[f"{kind}_status"] = [
            sentiment_status(score, label)
            for score, label in zip(rows[f"{kind}_sentiment_score"], rows[f"{kind}_sentiment_label"])
        ]
        rows[f"{kind}_direction"] = rows[f"{kind}_direction"].fillna("Unavailable").str.capitalize()
    social = data["social"]
    rows["social_mentions"] = rows.ticker.map(social.groupby("ticker").size()).fillna(0).astype(int)
    positions = data["scores"].dropna(subset=["position"])
    positions = positions.loc[positions.position.astype(str).str.strip().ne("")]
    rows["position"] = rows.ticker.map(latest_rows(positions, "published_at_utc").set_index("ticker").position)
    rows["coverage"] = rows.apply(
        lambda row: "Price unavailable" if pd.isna(row.close) else (
            "Forecast unavailable" if pd.isna(row.predicted_next_close) else "Forecast available"
        ), axis=1,
    )
    return rows.drop(columns=["news_sentiment_label", "social_sentiment_label"])


def stock_rankings(data, stocks):
    st.subheader("Stock rankings")
    exchange = st.selectbox("Exchange", ["All exchanges", *sorted({stock["exchange"] for stock in stocks.values()})])
    ranks = ranking_frame(data, stocks)
    if exchange != "All exchanges":
        ranks = ranks.loc[ranks.exchange.eq(exchange)]
    ranks = ranks.sort_values(["social_mentions", "news_sentiment_score", "ticker"], ascending=[False, False, True])
    st.caption("Click a column header to sort. Social mentions count saved posts. Zero collected posts can indicate missing coverage.")
    if not data["forecasts"].empty and all(
        field in data["forecasts"] and data["forecasts"][field].eq(False).all()
        for field in ("model_uses_news_sentiment", "model_uses_social_sentiment")
    ):
        st.caption("Saved forecasts are price-only. News and social direction describe sentiment separately.")
    labels = {
        "ticker": "Ticker", "name": "Asset", "exchange": "Exchange", "currency": "Currency",
        "close": "Completed close", "news_sentiment_score": "News score", "news_status": "News sentiment",
        "social_sentiment_score": "Social score", "social_status": "Social sentiment",
        "news_direction": "News direction", "social_direction": "Social direction",
        "social_mentions": "Social mentions", "predicted_next_close": "Forecast close",
        "predicted_change_pct": "Forecast change (%)", "predicted_direction": "Forecast direction",
        "forecast_date": "Forecast session", "frozen_at_utc": "Prospectively frozen (UTC)",
        "support": "Support", "resistance": "Resistance", "position": "Explicit position", "coverage": "Data status",
    }
    styled = ranks.rename(columns=labels).style.map(
        lambda value: f"color: {COLORS.get(str(value).lower(), GRAY)}",
        subset=["News sentiment", "Social sentiment"],
    )
    st.dataframe(styled, hide_index=True, width="stretch",
                 column_order=["Ticker", "Asset", "Exchange", "Currency", "Completed close", "News score",
                               "News sentiment", "Social score", "Social sentiment", "Social mentions",
                               "News direction", "Social direction", "Forecast close", "Forecast change (%)",
                               "Forecast direction", "Forecast session", "Prospectively frozen (UTC)",
                               "Explicit position", "Support", "Resistance", "Data status"])


def article_table(data, ticker=None):
    news = data["news"] if ticker is None else scoped(data["news"], ticker)
    news = news.sort_values("published_at_utc", ascending=False)
    scores = source_scores(data, "news").sort_values("analyzed_at_utc").drop_duplicates(["ticker", "record_id"], keep="last")
    articles = news.merge(scores[["ticker", "record_id", "sentiment_label", "sentiment_score"]],
                          left_on=["ticker", "article_id"], right_on=["ticker", "record_id"], how="left")
    articles["Sentiment"] = [sentiment_status(score, label)
                             for score, label in zip(articles.sentiment_score, articles.sentiment_label)]
    articles["Published"] = articles.published_at_utc.map(timestamp)
    table(articles[["ticker", "headline", "Published", "Sentiment", "sentiment_score", "article_id"]],
          {"ticker": "Ticker", "headline": "Article", "sentiment_score": "Score", "article_id": "Source"},
          column_config={"Source": st.column_config.LinkColumn(display_text="Open article")})


def stock_analysis(data, stocks):
    st.subheader("Stock analysis")
    ticker = st.selectbox("Stock", list(stocks), format_func=lambda key: f"{stocks[key]['name']} · {key}")
    stock = stocks[ticker]
    history = scoped(data["prices"], ticker).sort_values("trading_date")
    prediction = scoped(data["forecasts"], ticker)
    current = history.iloc[-1] if not history.empty else {}
    future = prediction.iloc[-1] if not prediction.empty else {}
    scores = latest_rows(scoped(source_scores(data, "news"), ticker), "published_at_utc")
    latest = scores.iloc[-1] if not scores.empty else {}
    sentiment = sentiment_status(latest.get("sentiment_score"), latest.get("sentiment_label"))
    score = latest.get("sentiment_score")
    st.caption(f"{stock['exchange']} · {stock['currency']}")
    metrics([
        ("Completed close", number(current.get("close"))),
        ("Next-session forecast", number(future.get("predicted_next_close"))),
        ("Forecast change", f"{future['predicted_change_pct']:+.2f}%"
         if pd.notna(future.get("predicted_change_pct")) else "Unavailable"),
        ("Latest news sentiment", f"{sentiment} · {score:+.2f}" if sentiment != "Unavailable" else sentiment),
    ])
    if len(future):
        news_used = future.get("model_uses_news_sentiment") == True
        social_used = future.get("model_uses_social_sentiment") == True
        inputs = "price + news + social" if social_used else ("price + news" if news_used else "price only")
        st.caption(f"{future.get('forecast_date')} forecast · {MODELS.get(future.get('model_type'), 'Saved model')} · "
                   f"{inputs} · forecast direction {future.get('predicted_direction', 'Unavailable')}")
        if pd.notna(future.get("frozen_at_utc")):
            st.caption(f"Prospectively frozen · {timestamp(future.get('frozen_at_utc'))}")
        else:
            st.caption("Saved forecast without a prospective freeze.")
    if not scores.empty:
        st.markdown(
            f":{ {'Positive': 'green', 'Negative': 'red'}.get(sentiment, 'gray') }"
            f"[News sentiment: {sentiment}] · {timestamp(latest.get('published_at_utc'))}"
        )
    if history.empty:
        st.info("No completed price series is available for this stock.")
    else:
        left, right = st.columns([2, 1])
        with left:
            period = st.selectbox("History window", [20, 60, 120, "All"], index=1,
                                  format_func=lambda value: "All saved sessions" if value == "All" else f"{value} sessions")
        with right:
            selected = st.multiselect("Moving averages", [5, 10, 20], default=[5, 20],
                                      format_func=lambda days: f"MA {days}")
        shown = history if period == "All" else history.tail(period)
        fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=.06, row_heights=[.75, .25])
        fig.add_trace(go.Candlestick(
            x=shown.trading_date, open=shown.open, high=shown.high, low=shown.low, close=shown.close,
            increasing_line_color=GREEN, decreasing_line_color=RED, name="Daily OHLC",
        ), row=1, col=1)
        for days, color in zip((5, 10, 20), (BLUE, "#bc9af2", GOLD)):
            field = f"price_ma_{days}"
            if days in selected and field in shown:
                fig.add_trace(go.Scatter(x=shown.trading_date, y=shown[field], name=f"MA {days}",
                                         line={"color": color, "width": 1.5}), row=1, col=1)
        for kind, color in (("support", GREEN), ("resistance", RED)):
            value = current.get(f"price_{kind}_20", future.get(kind))
            if pd.notna(value):
                fig.add_hline(y=value, line_dash="dot", line_color=color,
                              annotation_text=f"{kind.capitalize()} {value:,.2f}", row=1, col=1)
        if pd.notna(future.get("predicted_next_close")) and future.get("latest_completed_date") == current.trading_date:
            fig.add_trace(go.Scatter(
                x=[current.trading_date, future.get("forecast_date")],
                y=[current.close, future.get("predicted_next_close")], name="Next-session forecast",
                mode="lines+markers", line={"color": BLUE, "dash": "dash"}, marker={"symbol": "diamond", "size": 8},
            ), row=1, col=1)
        fig.add_trace(go.Bar(x=shown.trading_date, y=shown.volume,
                             marker_color=shown.close.ge(shown.open).map({True: GREEN, False: RED}),
                             name="Volume", showlegend=False, opacity=.65), row=2, col=1)
        fig.update_layout(xaxis_rangeslider_visible=False)
        fig.update_yaxes(title_text=stock["currency"], row=1, col=1)
        fig.update_yaxes(title_text="Volume", row=2, col=1)
        plot(fig, 530)
    st.markdown("#### Source articles")
    article_table(data, ticker)


def sentiment_analytics(data, stocks):
    st.subheader("Sentiment analytics")
    for panel, kind in zip(st.columns(2), ("news", "social")):
        with panel:
            scores = source_scores(data, kind)
            st.markdown(f"#### {kind.capitalize()} sentiment")
            if scores.empty:
                st.info(f"{kind.capitalize()} sentiment unavailable. No scored observations.")
                continue
            counts = scores.sentiment_label.value_counts().reindex(COLORS, fill_value=0)
            fig = go.Figure(go.Bar(x=[label.capitalize() for label in counts.index], y=counts,
                                   marker_color=[COLORS[label] for label in counts.index], text=counts))
            fig.update_yaxes(title="Scored observations", rangemode="tozero")
            plot(fig, 255)
            latest = latest_rows(scores, "published_at_utc")
            fig = px.bar(latest, x="ticker", y="sentiment_score", color="sentiment_label",
                         color_discrete_map=COLORS,
                         labels={"ticker": "Ticker", "sentiment_score": "Latest score", "sentiment_label": "Sentiment"})
            fig.update_yaxes(range=[-1, 1])
            plot(fig, 300)
    st.caption("Distributions include scored records only. Neutral is a scored label. Unavailable means no saved score.")
    st.markdown("#### Coverage by ticker")
    coverage = ranking_frame(data, stocks)
    articles = data["news"].groupby("ticker").size()
    coverage["News articles"] = coverage.ticker.map(articles).fillna(0).astype(int)
    table(coverage[["ticker", "exchange", "News articles", "social_mentions", "news_status", "social_status"]],
          {"ticker": "Ticker", "exchange": "Exchange", "social_mentions": "Social posts",
           "news_status": "Latest news sentiment", "social_status": "Latest social sentiment"})
    st.markdown("#### Article timeline")
    article_table(data)


def model_performance(data, stocks):
    st.subheader("Model performance")
    st.caption("Held-out price-only evaluation. Displayed news context is separate from model inputs.")
    metrics_frame = data["metrics"]
    aggregate = metrics_frame.loc[metrics_frame.scope.eq("ticker_macro") & metrics_frame.variant.eq("price_only")].copy()
    aggregate["model"] = aggregate.model.map(MODELS)
    if not aggregate.empty:
        st.markdown("#### Held-out comparison")
        fig = px.bar(aggregate, x="model", y="mape_pct", color="model", text_auto=".3f",
                     color_discrete_sequence=[GREEN, BLUE, GOLD], labels={"model": "Model", "mape_pct": "Macro MAPE (%)"})
        fig.update_layout(showlegend=False)
        plot(fig, 260)
    table(aggregate.reindex(columns=["model", "rows", "mae_pct_of_prior_close", "rmse_pct_of_prior_close",
                                    "mape_pct", "direction_accuracy_pct", "mape_delta_vs_naive_pp"]).round(3),
          {"model": "Model", "rows": "Test rows", "mae_pct_of_prior_close": "MAE (% of prior close)",
           "rmse_pct_of_prior_close": "RMSE (% of prior close)", "mape_pct": "Macro MAPE (%)",
           "direction_accuracy_pct": "Directional accuracy (%)", "mape_delta_vs_naive_pp": "MAPE vs baseline (pp)"})
    manifest = data["manifest"].get("variants", {}).get("price_only", {})
    if manifest.get("selected_model") == "naive":
        validation = data["validation"]
        validation = validation.loc[validation.variant.eq("price_only")]
        errors = validation.groupby("model").validation_mape_pct.min()
        comparison = " · ".join(f"{MODELS[name]} {errors[name]:.3f}%" for name in MODELS if name in errors)
        st.info("Validation MAPE selected the prior-close baseline. A flat forecast gets direction "
                "right only when the next close is unchanged.")
        if comparison:
            st.caption(f"Best validation MAPE by model · {comparison}")
    st.markdown("#### Actual versus predicted")
    ticker = st.selectbox("Evaluation ticker", list(stocks), format_func=lambda key: f"{stocks[key]['name']} · {key}")
    test = scoped(data["tests"], ticker)
    test = test.loc[test.variant.eq("price_only")].sort_values("trading_date")
    if test.empty:
        st.info("No saved holdout predictions are available for this ticker.")
    else:
        # The forecast belongs to the next session, whose cutoff is stored with each label.
        test = test.assign(Session=pd.to_datetime(test.target_available_at_utc, utc=True, errors="coerce")
                           .dt.tz_convert(stocks[ticker]["timezone"]).dt.date)
        actual = test.drop_duplicates("Session")
        fig = go.Figure(go.Scatter(x=actual.Session, y=actual.target_next_close, name="Actual close",
                                   line={"color": "#f4f7ff", "width": 2.5}))
        for model, color in zip(MODELS, (GREEN, BLUE, GOLD)):
            estimates = test.loc[test.model.eq(model)]
            if not estimates.empty:
                fig.add_trace(go.Scatter(x=estimates.Session, y=estimates.predicted_close,
                                         name=MODELS[model], line={"color": color, "dash": "dot"}))
        fig.update_yaxes(title=stocks[ticker]["currency"])
        plot(fig, 370)
    local = scoped(metrics_frame, ticker)
    local = local.loc[local.variant.eq("price_only") & local.scope.eq("ticker")].copy()
    local["model"] = local.model.map(MODELS)
    table(local.reindex(columns=["model", "currency", "rows", "mae", "rmse", "mape_pct",
                                "direction_accuracy_pct", "mape_delta_vs_naive_pp"]).round(3),
          {"model": "Model", "currency": "Currency", "rows": "Test rows", "mae": "MAE", "rmse": "RMSE",
           "mape_pct": "MAPE (%)", "direction_accuracy_pct": "Directional accuracy (%)",
           "mape_delta_vs_naive_pp": "MAPE vs baseline (pp)"})


def data_source_status(data, stocks):
    st.subheader("Data source status")
    st.caption("Saved project status. Opening this dashboard does not call providers.")
    table(pd.DataFrame([
        ("Yahoo Finance", "Saved price history" if not data["prices"].empty else "Unavailable",
         "Completed daily sessions only."),
        ("Apify", "Integration verified in Phase 2B · collection blocked",
         "Two permitted social sources per exchange and a genuine ten-day sample are outstanding."),
        ("Exa", "Saved news available" if not data["news"].empty else "No saved news",
         "Historical publication filters cannot verify point-in-time content. Snapshot requires an eligible plan."),
        ("Gemini", "Saved inference available" if not data["scores"].empty else "No saved scores",
         "The approved free-tier pilot produced saved sentiment scores. This view does not check current quota."),
    ], columns=["Provider", "Status", "Detail"]))
    st.markdown("#### Assignment requirements")
    universe_status = "Complete" if set(data["prices"].ticker) >= set(stocks) else "Incomplete"
    news_status = "Pilot collected" if set(data["news"].ticker) >= set(stocks) else "Incomplete"
    table(pd.DataFrame([
        ("Five stocks per exchange with completed prices", universe_status),
        ("Recent financial news for both exchanges", news_status),
        ("Two compliant social sources per exchange", "Blocked"),
        ("Multilingual sentiment scoring", "Pilot complete" if not data["scores"].empty else "Unavailable"),
        ("Cutoff-aligned sentiment model evaluation", "Unavailable" if not data["coverage"].get(
            "labeled_news_rows", pd.Series(dtype=int)).gt(0).any() else "Aligned samples available"),
        ("Next-session prediction and chronological validation", "Price-only complete" if not data["metrics"].empty else "Unavailable"),
        ("Visual reporting", "Dashboard available"),
        ("Final assignment submission", "Pending"),
    ], columns=["Requirement", "Status"]))
    st.markdown("#### Saved model artifacts")
    artifacts = data["manifest"].get("variants", {})
    for key, label in (("price_only", "Price only"), ("price_news", "Price + news"),
                       ("price_news_social", "Price + news + social")):
        record = artifacts.get(key, {})
        selected = MODELS.get(record.get("selected_model"))
        available = int(record.get("eligible_labeled_rows", 0))
        detail = f"{selected} · {available:,} eligible labeled rows" if selected else (
            f"Unavailable · {available:,} eligible labeled rows"
        )
        st.markdown(f"**{label}** · {detail}")
    if data["model_files"]:
        st.caption("Local trained artifacts: " + ", ".join(data["model_files"]))


@st.cache_data(show_spinner=False)
def local_forecasts(prices_path, scores_path, model_dir, manifest, stocks, revisions):
    try:
        context = latest_context(scores_path, pd.Timestamp.now(tz="UTC"))
        return forecast(load_features(prices_path), stocks, manifest, model_dir, context, "price_only")
    except (OSError, ValueError, TypeError, KeyError, ImportError, EOFError):
        return pd.DataFrame(columns=REQUIRED["forecasts"])


def snapshot(data_dir, model_dir, stocks):
    processed = data_dir / "processed"
    data = {key: load_csv(processed / name, REQUIRED[key]) for key, name in FILES.items()}
    upcoming = load_csv(processed / "upcoming_session_predictions.csv", (
        "ticker", "latest_completed_date", "predicted_next_close", "frozen_at_utc",
    ))
    if not upcoming.empty:
        upcoming = upcoming.loc[upcoming["frozen_at_utc"].notna()]
        saved = pd.concat([data["forecasts"], upcoming], ignore_index=True)
        data["forecasts"] = latest_rows(saved, "latest_completed_date").drop(columns="_time")
        recent = raw_files(data_dir / "raw/closing_snapshots", REQUIRED["prices"])
        if not recent.empty:
            union = pd.concat([data["prices"], recent], ignore_index=True)
            data["prices"] = union.drop_duplicates(["ticker", "trading_date"], keep="last")
    data["news"] = deduplicate_news(raw_files(data_dir / "raw/news", (
        "ticker", "published_at_utc", "retrieved_at_utc", "headline", "source_url",
    )))
    data["social"] = raw_files(data_dir / "raw/social", (
        "ticker", "source", "post_id", "collected_at_utc",
    )).dropna(subset=["ticker", "source", "post_id"]).drop_duplicates(["source", "post_id", "ticker"])
    manifest_path = model_dir / "prediction_manifest.json"
    data["manifest"] = model_manifest(manifest_path, file_stamp(manifest_path))
    data["model_files"] = sorted(path.name for path in model_dir.glob("*.joblib") if path.is_file())

    price_model = data["manifest"].get("variants", {}).get("price_only", {})
    selected = price_model.get("selected_model")
    filename = price_model.get("model_files", {}).get(selected)
    # Existing CSVs take precedence. Only a trusted, local project artifact is eligible for fallback.
    trusted_model = selected == "naive" or (isinstance(filename, str) and filename in data["model_files"])
    if data["forecasts"].empty and not data["prices"].empty and trusted_model:
        prices, scores = processed / FILES["prices"], processed / FILES["scores"]
        revisions = tuple(file_stamp(path) for path in [prices, scores, manifest_path])
        if selected != "naive":
            revisions += (file_stamp(model_dir / filename),)
        data["forecasts"] = local_forecasts(prices, scores, model_dir, data["manifest"], stocks, revisions)
    return data


def main(data_dir=ROOT / "data", model_dir=ROOT / "models"):
    st.set_page_config(page_title="HengSeng Intelligence", page_icon="📈", layout="wide")
    st.html(STYLE)
    stocks = load_stocks()
    data = snapshot(Path(data_dir), Path(model_dir), stocks)
    with st.sidebar:
        st.markdown("### HengSeng Intelligence")
        page = st.radio("Workspace", PAGES, label_visibility="collapsed")
        st.divider()
        st.caption("Local research workspace")
    st.html("""
        <section class="hs-hero">
            <h1>HengSeng Intelligence</h1>
            <p>AI-Powered Stock Sentiment &amp; Price Analytics</p>
        </section>
    """)
    sections = [market_overview, stock_rankings, stock_analysis, sentiment_analytics,
                model_performance, data_source_status]
    sections[PAGES.index(page)](data, stocks)


if __name__ == "__main__":
    main()
