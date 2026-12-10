import type { Bar, Forecast } from "@/types/api";

export const marketRanges = [5, 20, 35] as const;
export type MarketRange = (typeof marketRanges)[number];

export const historyRanges = ["1M", "3M", "6M", "1Y", "All"] as const;
export type HistoryRange = (typeof historyRanges)[number];

export function inHistoryRange<T extends { trading_date: string }>(rows: T[], range: HistoryRange) {
  if (!rows.length || range === "All") return rows;
  const months = { "1M": 1, "3M": 3, "6M": 6, "1Y": 12 }[range];
  const end = new Date(`${rows[rows.length - 1].trading_date}T00:00:00Z`);
  const month = end.getUTCMonth() - months;
  const year = end.getUTCFullYear();
  const lastDay = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
  const start = new Date(Date.UTC(year, month, Math.min(end.getUTCDate(), lastDay))).toISOString().slice(0, 10);
  return rows.filter((row) => row.trading_date >= start);
}

export function isCandle(bar: Bar): bar is Bar & { open: number; high: number; low: number; close: number } {
  const { open, high, low, close } = bar;
  return open != null && high != null && low != null && close != null
    && [open, high, low, close].every(Number.isFinite)
    && low <= Math.min(open, close) && high >= Math.max(open, close);
}

export function matchedForecast(row: Forecast): row is Forecast & { actual_close: number; forecast_date: string } {
  return row.outcome_status === "matched_completed_close" && row.actual_close != null && row.forecast_date != null;
}

export function divergingBar(score: number) {
  return { width: `${Math.abs(score) * 50}%`, left: `${(1 + Math.min(score, 0)) * 50}%` };
}
