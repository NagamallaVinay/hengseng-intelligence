import { Fragment, lazy, Suspense, useState } from "react";
import { Link } from "react-router-dom";
import { DataTable, StockPicker, SummaryCard } from "@/components/research";
import { ErrorState, Loading } from "@/components/states";
import { useForecasts, useModels, useStocks } from "@/hooks/use-research";
import { useExchange } from "@/layouts/app-layout";
import type { Forecast } from "@/types/api";
import { matchedForecast } from "@/utils/charts";
import type { OutcomePoint } from "@/components/forecast-outcomes-chart";
import { modelName, percent, price, session, utcTime } from "@/utils/market";

const ForecastOutcomesChart = lazy(() => import("@/components/forecast-outcomes-chart"));
const timingLabels = {
  prospective: "Prospective / before target open",
  after_target_open_nonprospective: "After target open",
  retrospective_after_target_close: "Retrospective / after target close",
  before_forecast_cutoff_nonprospective: "Before source cutoff",
  unknown: "Timing unverified",
};
type Timing = keyof typeof timingLabels;
function timingGroup(row: Forecast): Timing {
  return row.timing && Object.hasOwn(timingLabels, row.timing) ? row.timing as Timing : "unknown";
}

export function PriceForecasts() {
  const exchange = useExchange();
  const query = useForecasts(exchange);
  const universe = useStocks();
  const [status, setStatus] = useState("all");
  const [evaluation, setEvaluation] = useState("all");
  const [ledgerStock, setLedgerStock] = useState("");
  const [selected, setSelected] = useState<string>();
  const stocks = (universe.data ?? []).filter((stock) => exchange === "all" || stock.exchange === exchange);
  const ticker = stocks.some((stock) => stock.ticker === selected) ? selected : stocks[0]?.ticker;
  const historical = useModels(ticker);
  const records = query.data ?? [];
  const matched = records.filter((row) => row.outcome_status === "matched_completed_close");
  const awaiting = records.filter((row) => row.outcome_status === "awaiting_completed_close");
  const prospective = records.filter((row) => row.timing === "prospective");
  const currentLedgerStock = stocks.some((stock) => stock.ticker === ledgerStock) ? ledgerStock : "";
  const visible = records.filter((row) =>
    (status === "all" || timingGroup(row) === status)
    && (evaluation === "all" || row.outcome_status === evaluation)
    && (!currentLedgerStock || row.ticker === currentLedgerStock),
  ).sort((a, b) => (b.forecast_date ?? "").localeCompare(a.forecast_date ?? "") || a.ticker.localeCompare(b.ticker));
  const grouped = Object.entries(timingLabels).map(([key, label]) => ({
    key, label, rows: visible.filter((row) => timingGroup(row) === key),
  })).filter(({ rows }) => rows.length > 0);
  const outcomes = grouped.flatMap(({ label, rows }) => {
    const byCurrency = new Map<string, OutcomePoint[]>();
    for (const row of rows.filter(matchedForecast)) {
      const stock = stocks.find((item) => item.ticker === row.ticker);
      if (!stock) continue;
      const points = byCurrency.get(stock.currency) ?? [];
      points.push({ ticker: row.ticker, date: row.forecast_date, frozen: utcTime(row.frozen_at_utc),
        actual: row.actual_close, predicted: row.predicted_next_close });
      byCurrency.set(stock.currency, points);
    }
    return [...byCurrency].map(([currency, points]) => ({ label, currency, points }));
  });
  const backtests = (historical.data?.holdout ?? [])
    .filter((point) => point.model === historical.data?.selected_price_model && point.variant === "price_only")
    .sort((a, b) => b.trading_date.localeCompare(a.trading_date));

  return <div className="page">
    <div className="page-heading"><h1>Price Forecasts</h1>
      <p>Saved price-only baseline forecasts and observed outcomes</p></div>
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
            <option value="all">All timing groups</option>
            {Object.entries(timingLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select></label>
          <label>Evaluation <select aria-label="Evaluation" value={evaluation} onChange={(event) => setEvaluation(event.target.value)}>
            <option value="all">All outcomes</option>
            <option value="matched_completed_close">Evaluated outcomes</option>
            <option value="awaiting_completed_close">Awaiting actuals</option>
          </select></label>
          <label>Ledger stock <select aria-label="Ledger stock" value={currentLedgerStock}
            onChange={(event) => setLedgerStock(event.target.value)}>
            <option value="">All stocks</option>
            {stocks.map((stock) => <option key={stock.ticker} value={stock.ticker}>{stock.name} ({stock.ticker})</option>)}
          </select></label>
        </div>
        {visible.length ? <DataTable label="Saved forecast ledger" stickyFirst columns={[
          "Company", "Latest saved close", "Forecast reference close", "Forecast close", "Change and direction", "Model",
          "Frozen at", "Input cutoff", "Target session", "Actual close", "Absolute error", "Evaluation",
        ]}>
          {grouped.map(({ key, label, rows }) => <Fragment key={key}>
            <tr className="forecast-group"><th colSpan={12}>{label} / {rows.length}</th></tr>
            {rows.map((row) => {
            const stock = stocks.find((item) => item.ticker === row.ticker);
            const currency = stock?.currency ?? "";
            const amount = (value: number | null | undefined) => currency ? price(value, currency) : "Unavailable";
            return <tr key={`${row.ticker}-${row.snapshot_id ?? row.forecast_date}-${row.model_type}`}>
              <th scope="row"><Link className="stock-link" to={`/stocks/${row.ticker}`}>{stock?.name ?? row.ticker}</Link>
                <small>{row.ticker} {stock?.exchange}</small></th>
              <td>{amount(stock?.latest_bar?.close)}<small>{session(stock?.latest_bar?.trading_date)}</small></td>
              <td>{amount(row.latest_completed_close)}<small>{session(row.latest_completed_date)}</small></td>
              <td>{amount(row.predicted_next_close)}</td>
              <td>{percent(row.predicted_change_pct)}
                <small className="capitalize">{row.predicted_direction === "neutral" ? "Flat" : row.predicted_direction ?? "Unavailable"}</small></td>
              <td>{modelName(row.model_type)}
                {row.feature_variant === "price_only" && <small>Price-only baseline</small>}</td>
              <td>{utcTime(row.frozen_at_utc)}</td>
              <td>{utcTime(row.input_cutoff_utc ?? row.forecast_cutoff_utc)}
                {row.input_cutoff_utc == null && row.forecast_cutoff_utc && <small>Source-session cutoff</small>}</td>
              <td>{session(row.forecast_date)}</td>
              <td>{amount(row.actual_close)}
                {row.actual_observed_at_utc && <small>{utcTime(row.actual_observed_at_utc)}</small>}</td>
              <td>{amount(row.abs_error)}{row.abs_percentage_error != null && <small>{row.abs_percentage_error.toFixed(2)}%</small>}</td>
              <td><span className="status-chip" data-status={matchedForecast(row) ? "complete" : "pending"}>
                {matchedForecast(row) ? "Evaluated"
                  : row.outcome_status === "awaiting_completed_close" ? "Awaiting actual close" : "Evaluation unavailable"}
              </span></td>
            </tr>;
            })}
          </Fragment>)}
        </DataTable> : <p className="empty-state">No saved forecasts match this view.</p>}
        <p className="table-note">The prior-close baseline carries the reference close forward using price data alone.
          Outcomes require a saved completed close for the exact target session. Prospective evaluation requires a freeze before target open.</p>
      </section>
      <section className="panel" aria-labelledby="forecast-outcomes">
        <div className="panel-header"><div><h2 id="forecast-outcomes">Actual versus predicted closes</h2>
          <p>Matched target sessions grouped by forecast timing and trading currency</p></div></div>
        {outcomes.length > 0 ? <Suspense fallback={<p className="empty-state" role="status">Loading matched outcome charts</p>}>
          {outcomes.map(({ label, currency, points }) =>
            <ForecastOutcomesChart key={`${label}-${currency}`} label={label} currency={currency} points={points} />)}
        </Suspense> : <p className="empty-state">No matched forecast outcomes for this selection.</p>}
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
