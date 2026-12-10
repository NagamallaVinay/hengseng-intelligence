import { ColorType, createChart } from "lightweight-charts";
import { useEffect, useRef, useState, type RefObject } from "react";
import { useTheme } from "@/components/theme-provider";
import { Button } from "@/components/ui/button";
import { session } from "@/utils/market";
import type { IChartApi, Time } from "lightweight-charts";

export function chartColor(name: string) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

export function chartDate(time: Time | undefined) {
  if (typeof time === "string" || time === undefined) return time;
  if (typeof time === "number") return new Date(time * 1000).toISOString().slice(0, 10);
  return new Date(Date.UTC(time.year, time.month - 1, time.day)).toISOString().slice(0, 10);
}

export function useFinancialChart(ready: boolean) {
  const container = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const [viewport, setViewport] = useState<string>();
  const { resolved } = useTheme();
  useEffect(() => {
    if (!ready || !container.current) return;
    const instance = createChart(container.current, {
      autoSize: true,
      timeScale: { borderVisible: false, fixLeftEdge: true, fixRightEdge: true },
      rightPriceScale: { borderVisible: false },
    });
    chart.current = instance;
    const scale = instance.timeScale();
    scale.subscribeVisibleTimeRangeChange((range) => {
      setViewport(range ? `${session(chartDate(range.from))} to ${session(chartDate(range.to))}` : undefined);
    });
    return () => {
      chart.current = null;
      instance.remove();
    };
  }, [ready]);

  useEffect(() => {
    const grid = { color: chartColor("--chart-grid") };
    const crosshair = { color: chartColor("--axis"), labelBackgroundColor: chartColor("--chart-label") };
    chart.current?.applyOptions({
      layout: {
        background: { type: ColorType.Solid, color: chartColor("--surface") },
        textColor: chartColor("--muted-foreground"),
        attributionLogo: true,
      },
      grid: { vertLines: grid, horzLines: grid },
      crosshair: { vertLine: crosshair, horzLine: crosshair },
    });
  }, [ready, resolved]);

  return { container, chart, resolved, viewport };
}

export function ChartViewControls({ chart, viewport }: { chart: RefObject<IChartApi | null>; viewport?: string }) {
  function move(zoom: number, pan: number) {
    const scale = chart.current?.timeScale();
    const range = scale?.getVisibleLogicalRange();
    if (!scale || !range) return;
    const width = range.to - range.from;
    const center = (range.to + range.from) / 2 + width * pan;
    const half = Math.max(2, width * zoom / 2);
    scale.setVisibleLogicalRange({ from: center - half, to: center + half });
  }
  return <><div className="segmented chart-view-controls" role="group" aria-label="Chart viewport">
    <Button variant="ghost" size="compact" onClick={() => move(.65, 0)}>Zoom in</Button>
    <Button variant="ghost" size="compact" onClick={() => move(1.5, 0)}>Zoom out</Button>
    <Button variant="ghost" size="compact" onClick={() => move(1, -.25)}>Pan left</Button>
    <Button variant="ghost" size="compact" onClick={() => move(1, .25)}>Pan right</Button>
    <Button variant="ghost" size="compact" onClick={() => chart.current?.timeScale().fitContent()}>Reset view</Button>
  </div>{viewport && <p className="table-note chart-viewport" aria-label="Visible chart dates">Visible dates {viewport}</p>}</>;
}
