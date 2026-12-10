import { lazy, Suspense, useState } from "react";
import { Link } from "react-router-dom";
import { DataTable, StockPicker } from "@/components/research";
import { ErrorState, Loading } from "@/components/states";
import { useModels, useStocks } from "@/hooks/use-research";
import type { ModelMetric } from "@/types/api";
import { historyRanges, inHistoryRange, type HistoryRange } from "@/utils/charts";
import { Button } from "@/components/ui/button";
import { modelName, session } from "@/utils/market";

const HoldoutChart = lazy(() => import("@/components/holdout-chart"));

function metric(value: number | null | undefined, suffix = "") {
  return value == null ? "Unavailable" : `${value.toLocaleString("en", { maximumFractionDigits: 3 })}${suffix}`;
}

function MetricChart({ title, values, minimumScale = 0 }: {
  title: string; values: { model: string; value: number | null }[]; minimumScale?: number;
}) {
  const max = Math.max(minimumScale, ...values.map(({ value }) => value ?? 0), 0.01);
  return <figure className="metric-figure" aria-label={title}>
    <figcaption>{title}</figcaption>
    {values.some(({ value }) => value != null) ? <ul className="metric-bars">
      {values.map(({ model, value }) => <li key={model}>
        <span>{modelName(model)}</span>
        <div className="metric-track" aria-hidden="true">{value != null && <i style={{ width: `${100 * value / max}%` }} />}</div>
        <strong>{metric(value, "%")}</strong>
      </li>)}
    </ul> : <p className="muted">No saved metric values.</p>}
  </figure>;
}

function HoldoutTable({ title, rows, macro }: { title: string; rows: ModelMetric[]; macro?: boolean }) {
  return rows.length ? <DataTable label={title} columns={["Model", "Variant", "Samples",
    macro ? "Normalized MAE" : "MAE", macro ? "Normalized RMSE" : "RMSE", "MAPE", "Direction accuracy"]}>
    {rows.map((row) => <tr key={`${row.variant}-${row.model}-${row.scope}`}>
      <th scope="row">{modelName(row.model)}</th><td>{row.variant.replaceAll("_", " ")}</td>
      <td>{row.rows ?? "Unavailable"}</td>
      <td>{macro ? metric(row.mae_pct_of_prior_close, "%") : metric(row.mae, row.currency ? ` ${row.currency}` : "")}</td>
      <td>{macro ? metric(row.rmse_pct_of_prior_close, "%") : metric(row.rmse, row.currency ? ` ${row.currency}` : "")}</td>
      <td>{metric(row.mape_pct, "%")}</td><td>{metric(row.direction_accuracy_pct, "%")}</td>
    </tr>)}
  </DataTable> : <p className="empty-state">No saved holdout metrics for this selection.</p>;
}

export function ModelPerformance() {
  const universe = useStocks();
  const [selected, setSelected] = useState<string>();
  const [model, setModel] = useState<string>();
  const [range, setRange] = useState<HistoryRange>("All");
  const stocks = universe.data ?? [];
  const ticker = selected ?? stocks[0]?.ticker;
  const query = useModels(ticker);
  const data = query.data;
  const validation = [...(data?.validation ?? [])].sort((a, b) =>
    (a.validation_mape_pct ?? Infinity) - (b.validation_mape_pct ?? Infinity));
  const best = validation.filter((row, index) => validation.findIndex((other) =>
    other.model === row.model && other.variant === row.variant) === index);
  const winner = best.find((row) => row.variant === "price_only" && row.validation_mape_pct != null);
  const selection = data?.selection_metric === "validation_ticker_macro_mape"
    ? winner && winner.model === data.selected_price_model
      ? `${modelName(winner.model)} was selected at ${metric(winner.validation_mape_pct, "%")} validation MAPE.`
      : "The saved selection criterion is validation ticker-macro MAPE."
    : "";
  const macro = data?.metrics.filter((row) => row.scope === "ticker_macro") ?? [];
  const priceMetrics = macro.filter((row) => row.variant === "price_only");
  const baseline = priceMetrics.find(({ model }) => model === "naive");
  const holdoutMetrics = [
    { title: "Historical holdout MAPE", key: "mape_pct" },
    { title: "Directional accuracy", key: "direction_accuracy_pct", scale: 100 },
    { title: "Normalized MAE", key: "mae_pct_of_prior_close" },
    { title: "Normalized RMSE", key: "rmse_pct_of_prior_close" },
  ] as const;
  const tickerMetrics = data?.metrics.filter((row) => row.scope === "ticker" && row.ticker === ticker) ?? [];
  const models = [...new Set(data?.holdout.filter((row) => row.variant === "price_only").map((row) => row.model))];
  const activeModel = model && models.includes(model) ? model
    : data?.selected_price_model && models.includes(data.selected_price_model) ? data.selected_price_model : models[0];
  const predictions = data?.holdout.filter((row) => row.variant === "price_only" && row.model === activeModel)
    .sort((a, b) => a.trading_date.localeCompare(b.trading_date)) ?? [];
  const points = inHistoryRange(predictions, range);
  const currency = stocks.find((stock) => stock.ticker === ticker)?.currency;

  return <div className="page">
    <div className="page-heading"><h1>Model Performance</h1>
      <p>Chronological validation and historical holdout results</p></div>
    {(universe.isPending || ticker && query.isPending) && <Loading label="Loading model evaluation" />}
    {universe.isError && <ErrorState retry={() => void universe.refetch()} />}
    {query.isError && <ErrorState retry={() => void query.refetch()} />}
    {universe.data?.length === 0 && <p className="panel empty-state">No tracked assets are available.</p>}
    {ticker && <div className="panel research-controls">
      <StockPicker stocks={stocks} ticker={ticker} onChange={setSelected} />
    </div>}
    {data && <>
      <section className="panel" aria-labelledby="validation-heading">
        <div className="panel-header"><div><h2 id="validation-heading">Model comparison and validation</h2>
          <p>Selected price model &middot; {modelName(data.selected_price_model)}</p></div></div>
        <div className="metric-grid">
          <MetricChart title="Validation MAPE" values={best.filter((row) => row.variant === "price_only")
            .map((row) => ({ model: row.model, value: row.validation_mape_pct }))} />
        </div>
        {best.length ? <DataTable label="Validation results" columns={["Model", "Variant", "Validation samples", "Best validation MAPE"]}>
          {best.map((row) => <tr key={`${row.variant}-${row.model}`}>
            <th scope="row">{modelName(row.model)}{winner === row && <small>Lowest price-only validation MAPE</small>}</th>
            <td>{row.variant.replaceAll("_", " ")}</td><td>{row.validation_rows ?? "Unavailable"}</td>
            <td>{metric(row.validation_mape_pct, "%")}</td>
          </tr>)}
        </DataTable> : <p className="empty-state">No saved validation results are available.</p>}
        <p className="table-note">The comparison shows each model's best saved configuration across chronological validation windows.
          MAPE averages the per-asset percentage errors evenly. {selection}</p>
      </section>
      <section className="panel" aria-labelledby="holdout-overall">
        <div className="panel-header"><div><h2 id="holdout-overall">Historical holdout results</h2>
          <p>Aggregate across assets</p></div></div>
        <div className="metric-grid">
          {holdoutMetrics.map((item) => <MetricChart key={item.key} title={item.title}
            minimumScale={"scale" in item ? item.scale : undefined}
            values={priceMetrics.map((row) => ({ model: row.model, value: row[item.key] }))} />)}
        </div>
        {baseline?.direction_accuracy_pct != null && <p className="model-note">
          The prior-close baseline had {metric(baseline.direction_accuracy_pct, "%")} directional accuracy on the historical holdout.
          Price error measures the distance between closes. Directional accuracy measures how often the forecast correctly identified up, down or flat.
        </p>}
        <HoldoutTable title="Aggregate holdout metrics" rows={macro} macro />
        <p className="table-note">Normalized MAE and RMSE express errors as percentages of the prior close.
          Direction accuracy compares up, down and flat. Holdout sessions occur after the validation period.</p>
      </section>
      <section className="panel" aria-labelledby="holdout-chart">
        <div className="panel-header"><h2 id="holdout-chart">Holdout evaluation by stock</h2></div>
        {activeModel && <div className="research-controls">
          <label>Model <select aria-label="Model" value={activeModel} onChange={(event) => setModel(event.target.value)}>
            {models.map((item) => <option key={item} value={item}>{modelName(item)}</option>)}
          </select></label>
          <div className="segmented" role="group" aria-label="Holdout history range">
            {historyRanges.map((item) => <Button key={item} variant="ghost" size="compact" aria-pressed={range === item}
              onClick={() => setRange(item)}>{item}</Button>)}
          </div>
        </div>}
        {points.length && currency ? <>
          <p className="table-note">{points.length} predictions by source session &middot; {session(points[0].trading_date)} &ndash; {session(points.at(-1)?.trading_date)}</p>
          <Suspense fallback={<p className="empty-state" role="status">Loading holdout chart</p>}>
            <HoldoutChart points={points} currency={currency} />
          </Suspense>
        </> : <p className="empty-state">No saved holdout predictions are available for this stock.</p>}
        <HoldoutTable title="Stock holdout metrics" rows={tickerMetrics} />
      </section>
      <section className="panel" aria-labelledby="evaluation-method">
        <div className="panel-header"><h2 id="evaluation-method">Evaluation methodology and coverage</h2></div>
        <div className="research-copy">
          <p>Training uses chronologically available labels. Validation selects the model and the later holdout measures historical performance.
            The dataset covers the tracked HKEX and KRX stocks and historical price revisions were not independently verified.</p>
          {Object.entries(data.unavailable_variants).map(([variant, reason]) => <p key={variant}>
            <strong className="capitalize">{variant.replaceAll("_", " ")}</strong> &middot; {reason}.
          </p>)}
          <p>Prospective evaluation uses forecasts frozen before the target market opens. <Link className="inline-link" to="/forecasts">View frozen forecasts and outcomes</Link>.</p>
        </div>
      </section>
    </>}
  </div>;
}
