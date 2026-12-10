import { LineSeries, type MouseEventParams, type Time } from "lightweight-charts";
import { useEffect, useMemo, useState } from "react";
import { ChartViewControls, chartColor, chartDate, useFinancialChart } from "@/components/financial-chart";
import { Button } from "@/components/ui/button";
import { marketRanges, type MarketRange } from "@/utils/charts";
import type { PriceSeries, Stock } from "@/types/api";
import { indexSeries, price, session } from "@/utils/market";

export default function MarketChart({ series, stocks, range, setRange, hidden, setHidden }: {
  series: PriceSeries[]; stocks: Stock[]; range: MarketRange; setRange: (range: MarketRange) => void;
  hidden: string[]; setHidden: (update: (current: string[]) => string[]) => void;
}) {
  const [hovered, setHovered] = useState<string>();
  const indexed = useMemo(() => indexSeries(series, range), [series, range]);
  const visible = useMemo(() => indexed.filter(({ ticker }) => !hidden.includes(ticker)), [indexed, hidden]);
  const { chart, container, resolved, viewport } = useFinancialChart(visible.length > 0);
  const starts = visible.map(({ data }) => data[0].time).sort();
  const ends = visible.map(({ data }) => data[data.length - 1].time).sort();
  const date = hovered ?? ends.at(-1);
  const details = visible.flatMap(({ ticker, data }) => {
    const point = data.find((row) => row.time === date);
    const stock = stocks.find((row) => row.ticker === ticker);
    const close = series.find((row) => row.ticker === ticker)?.points.find((row) => row.trading_date === date)?.close;
    return point ? [{ ticker, name: stock?.name ?? ticker, close: stock ? price(close, stock.currency) : null, value: point.value }] : [];
  });

  useEffect(() => {
    const instance = chart.current;
    if (!instance) return;
    instance.applyOptions({ localization: { priceFormatter: (value: number) => value.toFixed(2) } });
    const lines = visible.map(({ ticker, data }) => {
      const color = chartColor(`--series-${indexed.findIndex((item) => item.ticker === ticker) % 10}`);
      const line = instance.addSeries(LineSeries, {
        color, lineWidth: 2, priceLineVisible: false, lastValueVisible: false,
      });
      line.setData(data.map(({ time, value }) => ({ time: time as Time, value })));
      return line;
    });
    const onMove = ({ time }: MouseEventParams<Time>) => setHovered(chartDate(time));
    instance.subscribeCrosshairMove(onMove);
    instance.timeScale().fitContent();
    return () => {
      if (chart.current === instance) {
        instance.unsubscribeCrosshairMove(onMove);
        lines.forEach((line) => instance.removeSeries(line));
      }
    };
  }, [chart, indexed, resolved, visible]);

  return <section className="panel chart-panel" aria-labelledby="performance-heading">
    <div className="panel-header">
      <div><h2 id="performance-heading">Market Performance</h2><p>Completed closes indexed to 100</p>
        {starts.length > 0 && <p>{session(starts[0])} &ndash; {session(ends.at(-1))}</p>}</div>
      {indexed.length > 0 && <div className="segmented" role="group" aria-label="Chart range in trading sessions">
        {marketRanges.map((item) => <Button key={item} variant="ghost" size="compact" aria-pressed={range === item}
          onClick={() => { setRange(item); setHovered(undefined); }}>{item}D</Button>)}
      </div>}
    </div>
    {visible.length ? <>
      <ChartViewControls chart={chart} viewport={viewport} />
      <div ref={container} className="chart" role="figure" aria-label="Indexed historical closing prices by ticker" />
      <div className="chart-readout" aria-label="Market chart values">
        <strong>{session(date)}</strong>
        <ul>{details.map(({ ticker, name, close, value }) => <li key={ticker}>
          {name} ({ticker}) <strong>{value.toFixed(2)}</strong> {close && <small>{close}</small>}
        </li>)}</ul>
      </div>
    </> : <div className="empty-state chart-empty"><p>{indexed.length
      ? "Select stocks to display their performance." : "No completed closes have been saved for this selection."}</p></div>}
    {indexed.length > 0 && <>
      <div className="chart-selection" role="group" aria-label="Series selection">
        <Button variant="ghost" size="compact" disabled={visible.length === indexed.length}
          onClick={() => { setHidden((current) => current.filter((ticker) => !indexed.some((row) => row.ticker === ticker))); setHovered(undefined); }}>Select All</Button>
        <Button variant="ghost" size="compact" disabled={!visible.length}
          onClick={() => { setHidden((current) => [...new Set([...current, ...indexed.map((row) => row.ticker)])]); setHovered(undefined); }}>Clear Selection</Button>
      </div>
      <div className="chart-legend" role="group" aria-label="Chart series">
        {indexed.map(({ ticker }, index) => {
          const name = stocks.find((stock) => stock.ticker === ticker)?.name;
          return <Button key={ticker} variant="ghost" size="compact" aria-pressed={!hidden.includes(ticker)}
            title={name ? `${name} (${ticker})` : ticker} aria-label={`Show ${ticker} series`}
            onClick={() => { setHidden((current) => current.includes(ticker)
              ? current.filter((item) => item !== ticker) : [...current, ticker]); setHovered(undefined); }}>
            <i style={{ backgroundColor: `var(--series-${index % 10})` }} aria-hidden="true" />{name} <small>{ticker}</small>
          </Button>;
        })}
      </div>
    </>}
  </section>;
}
