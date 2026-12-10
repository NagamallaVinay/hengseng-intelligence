import { lazy, Suspense } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArticleEvidence, SentimentPill, StockPicker, SummaryCard } from "@/components/research";
import { ErrorState, Loading } from "@/components/states";
import { StockWatchlist } from "@/components/watchlist";
import { useDataSources, useHistory, useOverview, useStock, useStocks } from "@/hooks/use-research";
import { useExchange } from "@/layouts/app-layout";
import { ApiError } from "@/services/api";
import { modelName, percent, price, session, utcTime } from "@/utils/market";

const StockHistoryChart = lazy(() => import("@/components/stock-history-chart"));

export function PageFoundation({ title, description }: { title: string; description: string }) {
  return <div className="page">
    <div className="page-heading"><h1>{title}</h1></div>
    <div className="panel empty-state"><p>{description}</p><Link className="inline-link" to="/">Return to Market Overview</Link></div>
  </div>;
}

export function MarketExplorer() {
  const exchange = useExchange();
  const overview = useOverview(exchange);
  return <div className="page">
    <div className="page-heading"><h1>Market Explorer</h1><p>Browse the tracked HKEX and KRX universe.</p></div>
    {overview.isPending && <Loading />}
    {overview.isError && <ErrorState retry={() => void overview.refetch()} />}
    {overview.data && <StockWatchlist stocks={overview.data.stocks} explorer />}
  </div>;
}

function StatusChip({ status }: { status: string }) {
  const normalized = status.toLowerCase();
  let tone = "pending";
  if (normalized.includes("blocked")) tone = "blocked";
  else if (normalized.includes("unavailable") || normalized.includes("incomplete")) tone = "unavailable";
  else if (normalized.includes("pilot")) tone = "pilot";
  else if (["complete", "saved", "evaluated", "dashboard available", "price-only complete"].includes(normalized)) tone = "complete";
  return <span className="status-chip" data-status={tone}>{status}</span>;
}

export function DataSources() {
  const query = useDataSources();
  return <div className="page">
    <div className="page-heading"><h1>Data Sources</h1><p>Saved provider records and assignment coverage</p></div>
    {query.isPending && <Loading label="Loading source status" />}
    {query.isError && <ErrorState retry={() => void query.refetch()} />}
    {query.data && <>
      <section className="panel" aria-labelledby="provider-heading">
        <div className="panel-header"><div><h2 id="provider-heading">Providers</h2>
          <p>Coverage reflects local artifacts. Connection status is unverified.</p></div></div>
        <div className="provider-grid">
          {query.data.sources.map(({ provider, status, detail, asset_count, record_count, exchanges, last_observed_at_utc, usage }) =>
            <article className="provider-card" key={provider}>
              <header><h3>{provider}</h3><StatusChip status={status} /></header>
              <p>{detail}</p>
              <dl>
                <div><dt>Saved records</dt><dd>{record_count.toLocaleString()} across {asset_count} assets</dd></div>
                <div><dt>Exchanges</dt><dd>{exchanges.join(", ") || "Unavailable"}</dd></div>
                <div><dt>Latest saved activity</dt><dd>{utcTime(last_observed_at_utc)}</dd></div>
                <div><dt>Last recorded run</dt><dd>{usage ?? "Unavailable"}</dd></div>
                <div><dt>Cumulative provider usage</dt><dd>Unavailable</dd></div>
              </dl>
            </article>)}
        </div>
      </section>
      <section className="panel" aria-labelledby="assignment-heading">
        <div className="panel-header"><h2 id="assignment-heading">Assignment requirements</h2></div>
        <div className="table-scroll" role="region" aria-label="Assignment requirements table" tabIndex={0}>
          <table className="status-table" aria-labelledby="assignment-heading">
            <thead><tr><th scope="col">Requirement</th><th scope="col">Status</th></tr></thead>
            <tbody>{query.data.assignment.map(({ requirement, status }) => <tr key={requirement}>
              <th scope="row">{requirement}</th><td><StatusChip status={status} /></td>
            </tr>)}</tbody>
          </table>
        </div>
      </section>
    </>}
  </div>;
}

export function StockAnalysis() {
  const { ticker } = useParams();
  const selected = ticker?.toUpperCase();
  const navigate = useNavigate();
  const universe = useStocks();
  const stock = useStock(selected);
  const history = useHistory(selected);
  const data = stock.data;
  const forecast = data?.forecast;
  const points = history.data?.bars ?? [];
  return <div className="page">
    <div className="page-heading"><h1>{data?.name ?? "Stock Analysis"}</h1>
      {data && <p>{data.ticker} &middot; {data.exchange} &middot; {data.currency}</p>}
    </div>
    {universe.isPending && <p role="status" className="muted">Loading stock selector</p>}
    {universe.isError && <ErrorState retry={() => void universe.refetch()} message="The tracked universe could not be loaded." />}
    {universe.data && <div className="panel research-controls">
      <StockPicker stocks={universe.data} ticker={selected} onChange={(value) => navigate(`/stocks/${value}`)} />
    </div>}
    {!selected && <p className="panel empty-state">Choose a tracked stock to view its saved prices, sentiment and forecast.</p>}
    {selected && stock.isPending && <Loading label="Loading stock details" />}
    {stock.isError && (stock.error instanceof ApiError && stock.error.status === 404
      ? <p className="panel empty-state" role="alert">{stock.error.message}</p>
      : <ErrorState retry={() => void stock.refetch()} />)}
    {data && <>
      <section className="kpis" aria-label="Stock summary">
        <SummaryCard label="Completed close" value={price(data.latest_bar?.close, data.currency)}
          detail={session(data.latest_bar?.trading_date)} />
        <SummaryCard label="News sentiment" value={<SentimentPill value={data.news_sentiment} />}
          detail={`${data.coverage.news_mentions} saved mentions`} />
        <SummaryCard label="Social sentiment" value={<SentimentPill value={data.social_sentiment} />}
          detail={data.coverage.social_mentions ? `${data.coverage.social_mentions} saved posts` : "No collected posts"} />
        <SummaryCard label="Forecast close" value={price(forecast?.predicted_next_close, data.currency)}
          detail={forecast && session(forecast.forecast_date)} />
      </section>
      <section className="panel" aria-labelledby="stock-history">
        <div className="panel-header"><div><h2 id="stock-history">Completed closing prices</h2><p>{data.currency} &middot; Saved trading sessions</p>
        </div></div>
        {history.isPending && <div className="skeleton loading-chart" role="status" aria-label="Loading recent closes" />}
        {history.isError && <ErrorState retry={() => void history.refetch()} />}
        {history.isSuccess && (points.length
          ? <Suspense fallback={<div className="skeleton loading-chart" role="status" aria-label="Loading stock chart" />}>
            <StockHistoryChart key={data.ticker} points={points} currency={data.currency} forecast={forecast} />
          </Suspense>
          : <p className="empty-state">No completed history has been saved for this stock.</p>)}
      </section>
      <section className="panel" aria-labelledby="stock-forecast">
        <div className="panel-header"><h2 id="stock-forecast">Saved next-session forecast</h2></div>
        {forecast ? <>
          <dl className="research-details">
            <div><dt>Model</dt><dd>{modelName(forecast.model_type)}</dd></div>
            <div><dt>Target session</dt><dd>{session(forecast.forecast_date)}</dd></div>
            <div><dt>Predicted direction</dt><dd className="capitalize">
              {forecast.predicted_direction === "neutral" ? "Flat" : forecast.predicted_direction ?? "Unavailable"} ({percent(forecast.predicted_change_pct)})
            </dd></div>
            <div><dt>Support</dt><dd>{price(forecast.support, data.currency)}</dd></div>
            <div><dt>Resistance</dt><dd>{price(forecast.resistance, data.currency)}</dd></div>
            <div><dt>Source-session cutoff</dt><dd>{utcTime(forecast.forecast_cutoff_utc)}</dd></div>
          </dl>
          <p className="table-note">{forecast.model_type === "naive" && "The prior-close baseline carries the latest completed close forward. "}
            {forecast.model_uses_news_sentiment === false && forecast.model_uses_social_sentiment === false
              ? "This price-only forecast uses past prices. The saved news scores provide context separately."
              : "See model performance for the available evaluation evidence."}
          </p>
        </> : <p className="empty-state">No saved forecast is available for this stock.</p>}
      </section>
      <section className="panel" aria-labelledby="stock-evidence">
        <div className="panel-header"><div><h2 id="stock-evidence">Supporting news</h2>
          <p>Latest available scores describe collected articles.</p></div></div>
        {data.position && <p className="table-note">Position stated in saved source material &middot; {data.position}</p>}
        <ArticleEvidence ticker={data.ticker} />
      </section>
    </>}
  </div>;
}
