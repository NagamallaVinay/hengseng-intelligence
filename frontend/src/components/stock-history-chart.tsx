import { CandlestickSeries, LineSeries, LineStyle, type MouseEventParams, type Time } from "lightweight-charts";
import { useEffect, useMemo, useState } from "react";
import { ChartViewControls, chartColor, chartDate, useFinancialChart } from "@/components/financial-chart";
import { Button } from "@/components/ui/button";
import type { Bar, Forecast } from "@/types/api";
import { historyRanges, inHistoryRange, isCandle, type HistoryRange } from "@/utils/charts";
import { price, session } from "@/utils/market";

export default function StockHistoryChart({ points, currency, forecast }: {
  points: Bar[]; currency: string; forecast?: Forecast | null;
}) {
  const [range, setRange] = useState<HistoryRange>("1Y");
  const [style, setStyle] = useState<"line" | "candle">("line");
  const [overlays, setOverlays] = useState(false);
  const [hovered, setHovered] = useState<string>();
  const bars = useMemo(() => inHistoryRange(points, range), [points, range]);
  const candles = useMemo(() => bars.filter(isCandle), [bars]);
  const useCandles = style === "candle" && candles.length > 0;
  const displayed = useCandles ? candles : bars;
  const current = displayed.find((row) => row.trading_date === hovered) ?? displayed.at(-1);
  const support = forecast?.support;
  const resistance = forecast?.resistance;
  const hasLevels = support != null || resistance != null;
  const { chart, container, resolved, viewport } = useFinancialChart(displayed.length > 0);

  useEffect(() => {
    const instance = chart.current;
    if (!instance) return;
    instance.applyOptions({ localization: { priceFormatter: (value: number) => price(value, currency) } });
    const upColor = chartColor("--positive");
    const downColor = chartColor("--negative");
    const series = useCandles
      ? instance.addSeries(CandlestickSeries, {
        upColor, downColor, borderUpColor: upColor, borderDownColor: downColor,
        wickUpColor: upColor, wickDownColor: downColor, priceLineVisible: false,
      })
      : instance.addSeries(LineSeries, { color: chartColor("--series-0"), lineWidth: 2, priceLineVisible: false });
    if (useCandles) {
      series.setData(candles.map(({ trading_date, open, high, low, close }) => ({
        time: trading_date as Time, open, high, low, close,
      })));
    } else {
      series.setData(bars.map(({ trading_date, close }) => close == null ? { time: trading_date as Time }
        : { time: trading_date as Time, value: close }));
    }
    if (overlays) {
      if (support != null) series.createPriceLine({ price: support, color: upColor, lineStyle: LineStyle.Dashed, title: "Snapshot support" });
      if (resistance != null) series.createPriceLine({ price: resistance, color: downColor, lineStyle: LineStyle.Dashed, title: "Snapshot resistance" });
    }
    const onMove = ({ time }: MouseEventParams<Time>) => setHovered(chartDate(time));
    instance.subscribeCrosshairMove(onMove);
    instance.timeScale().fitContent();
    return () => {
      if (chart.current === instance) {
        instance.unsubscribeCrosshairMove(onMove);
        instance.removeSeries(series);
      }
    };
  }, [bars, candles, chart, currency, overlays, resistance, resolved, support, useCandles]);

  return <>
    <div className="research-controls stock-chart-controls">
      <div className="segmented" role="group" aria-label="Stock history range">
        {historyRanges.map((item) => <Button key={item} variant="ghost" size="compact" aria-pressed={range === item}
          onClick={() => { setRange(item); setHovered(undefined); }}>{item}</Button>)}
      </div>
      <div className="segmented" role="group" aria-label="Stock chart type">
        <Button variant="ghost" size="compact" aria-pressed={!useCandles} onClick={() => setStyle("line")}>Line</Button>
        <Button variant="ghost" size="compact" aria-pressed={useCandles} disabled={!candles.length}
          onClick={() => setStyle("candle")}>Candlesticks</Button>
      </div>
      {hasLevels && <label><input type="checkbox" checked={overlays}
        onChange={(event) => setOverlays(event.target.checked)} /> Saved support and resistance</label>}
    </div>
    {displayed.length > 0 && <>
      <p className="table-note" aria-label="Displayed price history">
        {displayed.length} sessions / {session(displayed[0].trading_date)} to {session(displayed.at(-1)?.trading_date)}
        {useCandles && candles.length !== bars.length && ` / ${bars.length - candles.length} sessions omitted because OHLC is incomplete`}
      </p>
      <ChartViewControls chart={chart} viewport={viewport} />
      <div ref={container} className="chart" role="figure" aria-label={useCandles ? "Stock candlestick chart" : "Stock closing price chart"} />
      {current && <div className="chart-readout" aria-label="Stock chart values">
        <strong>{session(current.trading_date)}</strong>
        <ul>
          {useCandles && <><li>Open <strong>{price(current.open, currency)}</strong></li>
            <li>High <strong>{price(current.high, currency)}</strong></li>
            <li>Low <strong>{price(current.low, currency)}</strong></li></>}
          <li>Close <strong>{price(current.close, currency)}</strong></li>
          {current.volume != null && <li>Volume <strong>{current.volume.toLocaleString("en")}</strong></li>}
        </ul>
      </div>}
    </>}
    {!candles.length && <p className="table-note">Complete OHLC bars are unavailable for this range.</p>}
    {overlays && hasLevels && <p className="table-note">Snapshot reference levels across the viewport
      {forecast?.latest_completed_date ? ` / calculated as of ${session(forecast.latest_completed_date)}` : " / calculation date unavailable"}.
      These levels apply to the saved forecast snapshot only.</p>}
  </>;
}
