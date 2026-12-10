import { ColorType, LineSeries, createChart, type IChartApi, type ISeriesApi, type Time } from "lightweight-charts";
import { useEffect, useMemo, useRef, useState } from "react";
import { useTheme } from "@/components/theme-provider";
import { Button } from "@/components/ui/button";
import type { PriceSeries } from "@/types/api";
import { indexSeries, session } from "@/utils/market";

const ranges = [5, 20, 35] as const;

function readColor(name: string) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

export default function MarketChart({ series }: { series: PriceSeries[] }) {
  const [range, setRange] = useState<(typeof ranges)[number]>(35);
  const [hidden, setHidden] = useState<string[]>([]);
  const container = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const lines = useRef<ISeriesApi<"Line">[]>([]);
  const { resolved } = useTheme();
  const indexed = useMemo(() => indexSeries(series, range), [series, range]);
  const hasData = indexed.length > 0;
  const visible = indexed.filter(({ ticker }) => !hidden.includes(ticker));
  const starts = visible.map(({ data }) => data[0].time).sort();
  const ends = visible.map(({ data }) => data[data.length - 1].time).sort();

  useEffect(() => {
    if (!container.current) return;
    const instance = createChart(container.current, {
      autoSize: true,
      timeScale: { borderVisible: false, fixLeftEdge: true, fixRightEdge: true },
      rightPriceScale: { borderVisible: false },
      localization: { priceFormatter: (value: number) => value.toFixed(1) },
    });
    chart.current = instance;
    return () => {
      instance.remove();
      chart.current = null;
    };
  }, [hasData]);

  useEffect(() => {
    const instance = chart.current;
    if (!instance) return;
    lines.current = indexed.map(({ data }) => {
      const line = instance.addSeries(LineSeries, {
        lineWidth: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerRadius: 3,
      });
      line.setData(data.map(({ time, value }) => ({ time: time as Time, value })));
      return line;
    });
    instance.timeScale().fitContent();
    const created = lines.current;
    return () => {
      if (chart.current === instance) created.forEach((line) => instance.removeSeries(line));
      lines.current = [];
    };
  }, [indexed]);

  useEffect(() => {
    const grid = readColor("--chart-grid");
    const options = { color: grid };
    chart.current?.applyOptions({
      layout: {
        background: { type: ColorType.Solid, color: readColor("--surface") },
        textColor: readColor("--muted-foreground"),
        attributionLogo: true,
      },
      grid: { vertLines: options, horzLines: options },
      crosshair: {
        vertLine: { color: readColor("--axis"), labelBackgroundColor: readColor("--chart-label") },
        horzLine: { color: readColor("--axis"), labelBackgroundColor: readColor("--chart-label") },
      },
    });
    lines.current.forEach((line, index) => line.applyOptions({
      color: readColor(`--series-${index % 10}`),
      visible: !hidden.includes(indexed[index].ticker),
    }));
    chart.current?.timeScale().fitContent();
  }, [hidden, indexed, resolved]);

  return (
    <section className="panel chart-panel" aria-labelledby="performance-heading">
      <div className="panel-header">
        <div><h2 id="performance-heading">Market Performance</h2><p>Completed closes indexed to 100</p>
          {starts.length > 0 && <p>{session(starts[0])} &ndash; {session(ends.at(-1))}</p>}</div>
        {hasData && <div className="segmented" role="group" aria-label="Chart range in trading sessions">
          {ranges.map((item) => <Button key={item} variant="ghost" size="compact" aria-pressed={range === item}
            onClick={() => setRange(item)}>{item}D</Button>)}
        </div>}
      </div>
      {hasData ? <>
        <div ref={container} className="chart" role="figure" aria-label="Indexed historical closing prices by ticker" />
        <div className="chart-legend" role="group" aria-label="Chart series">
          {indexed.map(({ ticker }, index) => <Button key={ticker} variant="ghost" size="compact"
            aria-pressed={!hidden.includes(ticker)} aria-label={`Show ${ticker} series`}
            onClick={() => setHidden((current) => current.includes(ticker)
              ? current.filter((item) => item !== ticker) : [...current, ticker])}>
            <i style={{ backgroundColor: `var(--series-${index % 10})` }} aria-hidden="true" />{ticker}
          </Button>)}
        </div>
      </> : <div className="empty-state chart-empty"><p>No completed closes have been saved for this selection.</p></div>}
    </section>
  );
}
