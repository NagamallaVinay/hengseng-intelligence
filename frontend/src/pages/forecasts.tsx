import { useState } from "react";
import { Link } from "react-router-dom";
import { DataTable, StockPicker, SummaryCard } from "@/components/research";
import { ErrorState, Loading } from "@/components/states";
import { useForecasts, useModels, useStocks } from "@/hooks/use-research";
import { useExchange } from "@/layouts/app-layout";
import type { Forecast } from "@/types/api";
import { modelName, percent, price, session, utcTime } from "@/utils/market";

function timing(record: Forecast) {
  switch (record.timing) {
    case "prospective": return "Frozen before target open";
    case "after_target_open_nonprospective": return "Frozen after target open";
    case "retrospective_after_target_close": return "Frozen after target close";
    case "before_forecast_cutoff_nonprospective": return "Frozen before source cutoff";
    default: return "Timing unverified";
  }
}

export function PriceForecasts() {
  const exchange = useExchange();
  const query = useForecasts(exchange);
  const universe = useStocks();
  const [status, setStatus] = useState("all");
  const [selected, setSelected] = useState<string>();
  const stocks = (universe.data ?? []).filter((stock) => exchange === "all" || stock.exchange === exchange);
  const ticker = stocks.some((stock) => stock.ticker === selected) ? selected : stocks[0]?.ticker;
  const historical = useModels(ticker);
  const records = query.data ?? [];
  const matched = records.filter((row) => row.outcome_status === "matched_completed_close");
  const awaiting = records.filter((row) => row.outcome_status === "awaiting_completed_close");
  const prospective = records.filter((row) => row.timing === "prospective");
  const visible = records.filter((row) => {
    if (status === "prospective") return row.timing === "prospective";
    if (status === "other") return row.timing !== "prospective";
    if (status === "matched") return row.outcome_status === "matched_completed_close";
    if (status === "awaiting") return row.outcome_status === "awaiting_completed_close";
    return true;
  }).sort((a, b) => (b.forecast_date ?? "").localeCompare(a.forecast_date ?? "") || a.ticker.localeCompare(b.ticker));
  const backtests = (historical.data?.holdout ?? [])
    .filter((point) => point.model === historical.data?.selected_price_model && point.variant === "price_only")
    .sort((a, b) => b.trading_date.localeCompare(a.trading_date));

  return <div className="page">
    <div className="page-heading"><h1>Price Forecasts</h1>
      <p>Saved next-session forecast artifacts and observed outcomes</p></div>
    {(query.isPending || universe.isPending) && <Loading label="Loading saved forecasts" />}
    {query.isError && <ErrorState retry={() => void query.refetch()} />}
    {universe.isError && <ErrorState retry={() => void universe.refetch()} message="The tracked universe could not be loaded." />}
    {query.data && universe.data && <>
      <section className="kpis" aria-label="Forecast summary">
        <SummaryCard label="Assets with saved forecasts" value={new Set(records.map((row) => row.ticker)).size} />
        <SummaryCard label="Frozen prospectively" value={prospective.length} />
        <SummaryCard label="Matched to completed closes" value={matched.length} />
        <SummaryCard label="Awaiting completed close" value={awaiting.length} />
      </section>
      <section className="panel" aria-labelledby="forecast-ledger">
        <div className="panel-header"><div><h2 id="forecast-ledger">Saved forecast ledger</h2>
          <p>Frozen forecast timing and outcome status are tracked independently.</p></div></div>
        <div className="research-controls">
          <label>Forecast view <select aria-label="Forecast view" value={status} onChange={(event) => setStatus(event.target.value)}>
            <option value="all">All saved entries</option>
            <option value="prospective">Frozen prospective</option>
            <option value="other">Other saved timing</option>
            <option value="matched">Evaluated outcomes</option>
            <option value="awaiting">Awaiting actuals</option>
          </select></label>
        </div>
        {visible.length ? <DataTable label="Saved forecast ledger" columns={[
          "Company", "Latest saved close", "Forecast reference close", "Forecast close", "Change", "Direction", "Model",
          "Frozen at", "Input cutoff", "Target session", "Actual close", "Absolute error", "Evaluation",
        ]}>
          {visible.map((row) => {
            const stock = stocks.find((item) => item.ticker === row.ticker);
            const currency = stock?.currency ?? "";
            const amount = (value: number | null | undefined) => currency ? price(value, currency) : "Unavailable";
            return <tr key={`${row.ticker}-${row.snapshot_id ?? row.forecast_date}-${row.model_type}`}>
              <th scope="row"><Link className="stock-link" to={`/stocks/${row.ticker}`}>{stock?.name ?? row.ticker}</Link>
                <small>{row.ticker} {stock?.exchange}</small></th>
              <td>{amount(stock?.latest_bar?.close)}<small>{session(stock?.latest_bar?.trading_date)}</small></td>
              <td>{amount(row.latest_completed_close)}<small>{session(row.latest_completed_date)}</small></td>
              <td>{amount(row.predicted_next_close)}</td>
              <td>{percent(row.predicted_change_pct)}</td>
              <td className="capitalize">{row.predicted_direction === "neutral" ? "Flat" : row.predicted_direction ?? "Unavailable"}</td>
              <td>{modelName(row.model_type)}
                {row.feature_variant === "price_only" && <small>Price only</small>}</td>
              <td>{utcTime(row.frozen_at_utc)}<small>{timing(row)}</small></td>
              <td>{utcTime(row.input_cutoff_utc ?? row.forecast_cutoff_utc)}
                {row.input_cutoff_utc == null && row.forecast_cutoff_utc && <small>Source-session cutoff</small>}</td>
              <td>{session(row.forecast_date)}</td>
              <td>{amount(row.actual_close)}
                {row.actual_observed_at_utc && <small>{utcTime(row.actual_observed_at_utc)}</small>}</td>
              <td>{amount(row.abs_error)}{row.abs_percentage_error != null && <small>{row.abs_percentage_error.toFixed(2)}%</small>}</td>
              <td>{row.outcome_status === "matched_completed_close" ? "Evaluated"
                : row.outcome_status === "awaiting_completed_close" ? "Awaiting actual close" : "Evaluation unavailable"}</td>
            </tr>;
          })}
        </DataTable> : <p className="empty-state">No saved forecasts match this view.</p>}
        <p className="table-note">The prior-close baseline carries the reference close forward using price data alone.
          Outcomes require a saved completed close for the exact target session. Prospective evaluation requires a freeze before target open.</p>
      </section>
      {ticker && <section className="panel" aria-labelledby="backtest-forecasts">
        <div className="panel-header"><div><h2 id="backtest-forecasts">Historical holdout forecasts</h2>
          <p>Saved predictions from the selected price-only model on the held-out historical period.</p></div></div>
        <div className="research-controls"><StockPicker stocks={stocks} ticker={ticker} onChange={setSelected} /></div>
        {historical.isPending && <p className="empty-state" role="status">Loading holdout forecasts</p>}
        {historical.isError && <ErrorState retry={() => void historical.refetch()} />}
        {historical.data && (backtests.length ? <DataTable label="Historical holdout forecasts"
          columns={["Source session", "Target available", "Forecast close", "Actual close"]}>
          {backtests.map((row) => {
            const currency = row.currency ?? stocks.find((stock) => stock.ticker === ticker)?.currency;
            return <tr key={row.trading_date}>
              <th scope="row">{session(row.trading_date)}</th><td>{utcTime(row.target_available_at_utc)}</td>
              <td>{currency ? price(row.predicted_close, currency) : row.predicted_close}</td>
              <td>{currency ? price(row.target_next_close, currency) : row.target_next_close}</td>
            </tr>;
          })}
        </DataTable> : <p className="empty-state">No saved holdout forecasts for this asset and model.</p>)}
        <p className="table-note"><Link className="inline-link" to="/models">View model comparison and holdout charts</Link></p>
      </section>}
    </>}
  </div>;
}
