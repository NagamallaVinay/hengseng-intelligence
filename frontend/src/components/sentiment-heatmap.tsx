import { Link } from "react-router-dom";
import { Hint } from "@/components/ui/tooltip";
import type { Stock } from "@/types/api";
import { signed, utcTime } from "@/utils/market";

const states = ["positive", "neutral", "negative", "unavailable"] as const;

export function SentimentHeatmap({ stocks }: { stocks: Stock[] }) {
  return (
    <section className="panel heat-panel" aria-labelledby="heat-heading">
      <div className="panel-header"><div>
        <h2 id="heat-heading">Sentiment Heatmap</h2>
        <p>Latest scored news by ticker</p>
      </div></div>
      {stocks.length ? <div className="heat-grid">
        {stocks.map((stock) => {
          const score = stock.news_sentiment;
          const mood = score?.label ?? "unavailable";
          const intensity = score && Math.abs(score.score) >= 0.6 ? "high" : "low";
          return <Hint key={stock.ticker} side="top" text={<span className="heat-tooltip">
              <strong>{stock.name} ({stock.ticker})</strong>
              <span>{score ? `${score.label} ${signed(score.score)} / ${utcTime(score.published_at)}` : "Latest news score unavailable"}</span>
              <span>{stock.coverage.news_scored} scored of {stock.coverage.news_mentions} saved articles</span>
            </span>}><Link className="heat-tile" data-mood={mood} data-intensity={intensity}
            to={`/stocks/${stock.ticker}`} aria-label={`${stock.name}, ${stock.ticker}, ${mood}${score ? `, ${signed(score.score)}` : ""}`}>
            <strong>{stock.ticker}</strong>
            <span>{score ? signed(score.score) : "Unavailable"}</span>
            <small className="heat-company">{stock.name}</small>
          </Link></Hint>;
        })}
      </div> : <p className="empty-state">No tracked stocks in this selection.</p>}
      <ul className="heat-legend" aria-label="Sentiment categories">
        {states.map((state) => <li key={state} data-mood={state}><i aria-hidden="true" />{state}</li>)}
      </ul>
    </section>
  );
}
