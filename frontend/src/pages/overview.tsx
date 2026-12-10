import { Activity, Building2, Globe2, Newspaper } from "lucide-react";
import { lazy, Suspense, useState } from "react";
import { SentimentHeatmap } from "@/components/sentiment-heatmap";
import { ErrorState, Loading } from "@/components/states";
import { StockWatchlist } from "@/components/watchlist";
import { useOverview } from "@/hooks/use-research";
import type { MarketRange } from "@/utils/charts";
import { session } from "@/utils/market";
import { useExchange } from "@/layouts/app-layout";

const MarketChart = lazy(() => import("@/components/market-chart"));

export function MarketOverview() {
  const exchange = useExchange();
  const [range, setRange] = useState<MarketRange>(35);
  const [hidden, setHidden] = useState<string[]>([]);
  const overview = useOverview(exchange);
  const data = overview.data;
  return (
    <div className="page">
      <div className="page-heading">
        <h1>Market Overview</h1>
        <p>AI-Powered Stock Sentiment &amp; Price Analytics</p>
      </div>
      {overview.isPending && <Loading />}
      {overview.isError && <ErrorState retry={() => void overview.refetch()} />}
      {data && <>
        <section className="kpis" aria-label="Market summary">
          {[
            { label: "Tracked assets", value: data.tracked_assets, icon: Building2 },
            { label: "Exchanges", value: data.exchanges, icon: Globe2 },
            { label: "News articles", value: data.news_articles, icon: Newspaper },
            { label: "News sentiment coverage", value: `${data.stocks.filter((stock) => stock.news_sentiment != null).length} / ${data.tracked_assets}`, icon: Activity },
          ].map(({ label, value, icon: Icon }) => <div className="panel kpi" key={label}>
            <div><h2>{label}</h2><strong>{value}</strong></div>
            <span className="kpi-icon"><Icon size={19} strokeWidth={1.8} aria-hidden="true" /></span>
          </div>)}
        </section>
        <div className="overview-charts">
          <Suspense fallback={<div className="skeleton loading-chart" role="status" aria-label="Loading market chart" />}>
            <MarketChart key={exchange} series={data.market_series} stocks={data.stocks}
              range={range} setRange={setRange} hidden={hidden} setHidden={setHidden} />
          </Suspense>
          <SentimentHeatmap stocks={data.stocks} />
        </div>
        <p className="overview-freshness muted">Latest saved closes by exchange
          {data.freshness.map((market) => <span key={market.exchange}>
            {market.exchange} {session(market.latest_session)}
          </span>)}
        </p>
        <StockWatchlist stocks={data.stocks} />
      </>}
    </div>
  );
}
