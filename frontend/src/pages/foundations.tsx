import { lazy, Suspense } from "react";
import { Link, useParams } from "react-router-dom";
import { ErrorState, Loading } from "@/components/states";
import { StockWatchlist } from "@/components/watchlist";
import { useDataSources, useHistory, useOverview, useStock } from "@/hooks/use-research";
import { useExchange } from "@/layouts/app-layout";
import { ApiError } from "@/services/api";
import { price, session, signed } from "@/utils/market";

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
    {overview.data && <StockWatchlist stocks={overview.data.stocks} />}
  </div>;
}

export function DataSources() {
  const query = useDataSources();
  return <div className="page">
    <div className="page-heading"><h1>Data Sources</h1><p>Saved provider and assignment status</p></div>
    {query.isPending && <Loading label="Loading source status" />}
    {query.isError && <ErrorState retry={() => void query.refetch()} />}
    {query.data && <>
      <section className="panel" aria-labelledby="provider-heading">
        <div className="panel-header"><h2 id="provider-heading">Providers</h2></div>
        <div className="table-scroll" role="region" aria-label="Providers table" tabIndex={0}>
          <table className="status-table" aria-labelledby="provider-heading">
            <thead><tr><th scope="col">Provider</th><th scope="col">Status</th><th scope="col">Detail</th></tr></thead>
            <tbody>{query.data.sources.map(({ provider, status, detail }) => <tr key={provider}>
              <th scope="row">{provider}</th><td>{status}</td><td>{detail}</td>
            </tr>)}</tbody>
          </table>
        </div>
      </section>
      <section className="panel" aria-labelledby="assignment-heading">
        <div className="panel-header"><h2 id="assignment-heading">Assignment requirements</h2></div>
        <div className="table-scroll" role="region" aria-label="Assignment requirements table" tabIndex={0}>
          <table className="status-table" aria-labelledby="assignment-heading">
            <thead><tr><th scope="col">Requirement</th><th scope="col">Status</th></tr></thead>
            <tbody>{query.data.assignment.map(({ requirement, status }) => <tr key={requirement}>
              <th scope="row">{requirement}</th><td>{status}</td>
            </tr>)}</tbody>
          </table>
        </div>
      </section>
    </>}
  </div>;
}

export function StockAnalysis() {
  const { ticker } = useParams();
  const stock = useStock(ticker);
  const history = useHistory(ticker);
  if (!ticker) return <PageFoundation title="Stock Analysis" description="Select a stock from the global search or market watchlist." />;
  if (stock.isPending) return <div className="page"><Loading label="Loading stock details" /></div>;
  if (stock.isError) return stock.error instanceof ApiError && stock.error.status === 404
    ? <PageFoundation title="Stock unavailable" description={stock.error.message} />
    : <div className="page"><ErrorState retry={() => void stock.refetch()} /></div>;

  const data = stock.data;
  const points = history.data?.bars.filter((bar) => bar.close !== null) ?? [];
  const forecast = data.forecast;
  const inputs = forecast?.model_uses_social_sentiment === true || forecast?.model_uses_news_sentiment === true
    ? "Sentiment inputs recorded"
    : forecast?.model_uses_social_sentiment === false && forecast.model_uses_news_sentiment === false
      ? "Price-only model"
      : "Model input coverage unavailable";
  return <div className="page">
    <div className="page-heading"><h1>{data.name}</h1><p>{data.ticker} · {data.exchange} · {data.currency}</p></div>
    <section className="kpis" aria-label="Stock summary">
      <div className="panel kpi"><div><h2>Completed close</h2><strong>{price(data.latest_bar?.close, data.currency)}</strong>
        <small>{session(data.latest_bar?.trading_date)}</small></div></div>
      <div className="panel kpi"><div><h2>News sentiment</h2><strong>{data.news_sentiment
        ? `${data.news_sentiment.label} ${signed(data.news_sentiment.score)}` : "Unavailable"}</strong></div></div>
      <div className="panel kpi"><div><h2>Social sentiment</h2><strong>{data.social_sentiment
        ? `${data.social_sentiment.label} ${signed(data.social_sentiment.score)}` : "Unavailable"}</strong></div></div>
      <div className="panel kpi"><div><h2>Forecast close</h2><strong>{price(forecast?.predicted_next_close, data.currency)}</strong>
        {forecast && <small>{session(forecast.forecast_date)} · {inputs}</small>}</div></div>
    </section>
    <section className="panel" aria-labelledby="stock-history">
      <div className="panel-header"><div><h2 id="stock-history">Recent completed closes</h2><p>{data.currency}</p></div></div>
      {history.isPending && <div className="skeleton loading-chart" role="status" aria-label="Loading recent closes" />}
      {history.isError && <ErrorState retry={() => void history.refetch()} />}
      {history.isSuccess && (points.length
        ? <Suspense fallback={<div className="skeleton loading-chart" role="status" aria-label="Loading stock chart" />}>
          <StockHistoryChart points={points} currency={data.currency} />
        </Suspense>
        : <p className="empty-state">No completed history has been saved for this stock.</p>)}
    </section>
  </div>;
}
