import { ArrowDown, ArrowDownUp, ArrowUp, Search } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import type { Stock } from "@/types/api";
import { filterStocks, localTime, percent, price, session, signed, sortStocks, type StockSort } from "@/utils/market";

const columns: { key: StockSort; label: string; numeric?: boolean }[] = [
  { key: "name", label: "Company" }, { key: "ticker", label: "Ticker" }, { key: "exchange", label: "Exchange" },
  { key: "close", label: "Completed close", numeric: true }, { key: "sentiment", label: "News sentiment" },
  { key: "forecast", label: "Forecast close", numeric: true }, { key: "change", label: "Forecast change", numeric: true },
];

const explorerColumns: typeof columns = [
  ...columns.slice(0, 4), { key: "priceChange", label: "Close change", numeric: true },
  { key: "news", label: "News mentions", numeric: true }, { key: "social", label: "Social posts", numeric: true },
  columns[4], { key: "direction", label: "Predicted direction" }, { key: "availability", label: "Forecast" },
];

const rankings: { key: StockSort; label: string; method: string }[] = [
  { key: "mentions", label: "Mentions", method: "Total saved news mentions plus social posts, highest first." },
  { key: "sentiment", label: "Sentiment score", method: "Latest scored news per asset, highest first. Unscored assets appear last." },
  { key: "direction", label: "Predicted direction", method: "Up, then flat, then down. Assets with no saved direction appear last." },
];

export function StockWatchlist({ stocks, explorer = false }: { stocks: Stock[]; explorer?: boolean }) {
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<{ key: StockSort; descending: boolean }>({ key: "ticker", descending: false });
  const navigate = useNavigate();
  const heading = explorer ? "Tracked stocks" : "Market Watchlist";
  const ranking = rankings.find((item) => item.key === sort.key && sort.descending);
  const rows = sortStocks(filterStocks(stocks, query), sort.key, sort.descending);

  return (
    <section className="panel watchlist" aria-labelledby="watchlist-heading">
      <div className="panel-header">
        <div><h2 id="watchlist-heading">{heading}</h2><p>{rows.length} of {stocks.length} tracked assets</p></div>
        <label className="watch-search">
          <Search size={15} aria-hidden="true" />
          <input type="search" aria-label={explorer ? "Search tracked stocks" : "Search watchlist"} placeholder="Company or ticker" value={query}
            onChange={(event) => setQuery(event.target.value)} />
        </label>
      </div>
      {explorer && <div className="research-controls">
        <label>Rank by <select aria-label="Rank by" value={ranking?.key ?? ""} onChange={(event) => {
          const selected = rankings.find((item) => item.key === event.target.value);
          setSort(selected ? { key: selected.key, descending: true } : { key: "ticker", descending: false });
        }}>
          <option value="">Column sort</option>
          {rankings.map(({ key, label }) => <option key={key} value={key}>{label}</option>)}
        </select></label>
        <p className="muted" aria-live="polite">{ranking?.method ?? "Select a column heading to sort."}</p>
      </div>}
      <div className="table-scroll" role="region" aria-label={`${heading} table`} tabIndex={0}>
        <table aria-labelledby="watchlist-heading">
          <thead><tr>{(explorer ? explorerColumns : columns).map(({ key, label, numeric }) => {
            const active = sort.key === key;
            const Icon = !active ? ArrowDownUp : sort.descending ? ArrowDown : ArrowUp;
            return <th scope="col" className={numeric ? "number" : undefined} key={key}
              aria-sort={active ? (sort.descending ? "descending" : "ascending") : undefined}>
              <Button variant="ghost" size="compact" onClick={() => setSort((previous) => ({
                key, descending: previous.key === key ? !previous.descending : false,
              }))}>{label}<Icon size={13} aria-hidden="true" /></Button>
            </th>;
          })}</tr></thead>
          <tbody>{rows.map((stock) => {
            const target = `/stocks/${stock.ticker}`;
            const sentiment = stock.news_sentiment;
            const forecast = stock.forecast;
            const change = forecast?.predicted_change_pct;
            const direction = change == null || change === 0 ? undefined : change > 0 ? "positive" : "negative";
            return <tr key={stock.ticker} onClick={(event) => {
              if (!(event.target instanceof Element && event.target.closest("a"))) navigate(target);
            }}>
              <th scope="row"><Link className="stock-link" to={target}>{stock.name}</Link></th>
              <td className="ticker">{stock.ticker}</td>
              <td><span className="exchange-pill">{stock.exchange}</span></td>
              <td className="number">
                <span className={stock.latest_bar?.close == null ? "muted" : undefined}>{price(stock.latest_bar?.close, stock.currency)}</span>
                {stock.latest_bar && <small>{stock.latest_bar.scheduled_close_at
                  ? localTime(stock.latest_bar.scheduled_close_at, stock.timezone)
                  : session(stock.latest_bar.trading_date)}</small>}
              </td>
              {explorer && <>
                <td className="number">{percent(stock.price_change_pct)}</td>
                <td className="number">{stock.coverage.news_mentions}</td>
                <td className="number">{stock.coverage.social_mentions}</td>
              </>}
              <td><span className="sentiment-pill" data-mood={sentiment?.label ?? "unavailable"}>
                {sentiment ? `${sentiment.label} ${signed(sentiment.score)}` : "Unavailable"}
              </span></td>
              {explorer ? <>
                <td className="capitalize">{forecast?.predicted_direction === "neutral" ? "Flat" : forecast?.predicted_direction ?? "Unavailable"}</td>
                <td>{forecast ? "Saved" : "Unavailable"}</td>
              </> : <>
              <td className="number"><span className={!forecast ? "muted" : undefined}>
                {price(forecast?.predicted_next_close, stock.currency)}</span>
                {forecast?.forecast_date && <small>{session(forecast.forecast_date)}</small>}</td>
              <td className="number" data-direction={direction}>{change == null
                ? <span className="muted">Unavailable</span> : `${signed(change)}%`}</td>
              </>}
            </tr>;
          })}</tbody>
        </table>
      </div>
      {rows.length === 0 && <div className="empty-state"><p>{stocks.length
        ? "No stocks match this search." : "No tracked stocks in this selection."}</p></div>}
      <p className="table-note">Forecasts use saved model outputs. News sentiment is shown separately.</p>
    </section>
  );
}
