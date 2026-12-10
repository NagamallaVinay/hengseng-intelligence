import { ArrowDown, ArrowDownUp, ArrowUp, Minus, Search } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { divergingBar } from "@/utils/charts";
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
  const mostMentions = Math.max(1, ...rows.map(({ coverage }) => coverage.news_mentions + coverage.social_mentions));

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
          <tbody>{rows.map((stock, index) => {
            const target = `/stocks/${stock.ticker}`;
            const sentiment = stock.news_sentiment;
            const forecast = stock.forecast;
            const change = forecast?.predicted_change_pct;
            const closeChange = stock.price_change_pct;
            const closeDirection = closeChange == null || closeChange === 0 ? "neutral" : closeChange > 0 ? "positive" : "negative";
            const ChangeIcon = closeDirection === "positive" ? ArrowUp : closeDirection === "negative" ? ArrowDown : Minus;
            const mentions = stock.coverage.news_mentions + stock.coverage.social_mentions;
            const predicted = forecast?.predicted_direction;
            const direction = change == null || change === 0 ? undefined : change > 0 ? "positive" : "negative";
            return <tr key={stock.ticker} onClick={(event) => {
              if (!(event.target instanceof Element && event.target.closest("a"))) navigate(target);
            }}>
              <th scope="row"><Link className="stock-link" to={target}>{stock.name}</Link>
                {explorer && ranking && <small className="rank-index">Rank position {index + 1}</small>}</th>
              <td className="ticker">{stock.ticker}</td>
              <td><span className="exchange-pill">{stock.exchange}</span></td>
              <td className="number">
                <span className={stock.latest_bar?.close == null ? "muted" : undefined}>{price(stock.latest_bar?.close, stock.currency)}</span>
                {stock.latest_bar && <small>{stock.latest_bar.scheduled_close_at
                  ? localTime(stock.latest_bar.scheduled_close_at, stock.timezone)
                  : session(stock.latest_bar.trading_date)}</small>}
              </td>
              {explorer && <>
                <td className="number" data-direction={closeDirection}>
                  <span className="change-indicator">
                    {closeChange != null && <ChangeIcon size={13} aria-hidden="true" />}
                    {percent(closeChange)}{closeChange === 0 && <small>Unchanged</small>}
                  </span>
                </td>
                <td className="number">{stock.coverage.news_mentions}
                  {ranking?.key === "mentions" && <small className="rank-mentions">
                    <meter min={0} max={mostMentions} value={mentions} aria-label="Combined mentions" />{mentions} total
                  </small>}
                </td>
                <td className="number">{stock.coverage.social_mentions}</td>
              </>}
              <td><span className="sentiment-pill" data-mood={sentiment?.label ?? "unavailable"}>
                {sentiment ? `${sentiment.label} ${signed(sentiment.score)}` : "Unavailable"}
              </span>
                {explorer && ranking?.key === "sentiment" && sentiment && <span className="rank-track" aria-hidden="true">
                  <i data-mood={sentiment.label} style={divergingBar(sentiment.score)} />
                </span>}
              </td>
              {explorer ? <>
                <td className="capitalize">
                  <span className="change-indicator" data-direction={predicted === "up" ? "positive" : predicted === "down" ? "negative" : "neutral"}>
                    {predicted === "up" ? <ArrowUp size={13} aria-hidden="true" /> : predicted === "down"
                      ? <ArrowDown size={13} aria-hidden="true" /> : predicted === "neutral" && <Minus size={13} aria-hidden="true" />}
                    {predicted === "neutral" ? "Flat" : predicted ?? "Unavailable"}
                  </span>
                  {forecast?.model_type === "naive" && <small>Prior-close baseline</small>}
                </td>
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
