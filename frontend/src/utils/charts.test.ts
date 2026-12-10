import { describe, expect, it } from "vitest";
import { divergingBar, inHistoryRange, isCandle, matchedForecast } from "@/utils/charts";
import type { Bar, Forecast } from "@/types/api";

describe("chart data", () => {
  const bar: Bar = { trading_date: "2024-03-31", scheduled_close_at: null,
    open: 9, high: 11, low: 8, close: 10, volume: null };

  it("uses calendar months from the last saved session and clamps month ends", () => {
    const rows = ["2023-01-01", "2024-02-28", "2024-02-29", "2024-03-31"].map((trading_date) => ({ trading_date }));
    expect(inHistoryRange(rows, "1M")).toEqual(rows.slice(2));
    expect(inHistoryRange(rows, "3M")).toEqual(rows.slice(1));
    expect(inHistoryRange(rows, "All")).toEqual(rows);
    expect(inHistoryRange([], "6M")).toEqual([]);
  });

  it("requires real, consistent OHLC for a candlestick", () => {
    expect(isCandle(bar)).toBe(true);
    expect(isCandle({ ...bar, open: null })).toBe(false);
    expect(isCandle({ ...bar, high: 9 })).toBe(false);
    expect(isCandle({ ...bar, low: Number.NaN })).toBe(false);
  });

  it("draws signed sentiment around the zero midpoint", () => {
    expect(divergingBar(-0.5)).toEqual({ left: "25%", width: "25%" });
    expect(divergingBar(0)).toEqual({ left: "50%", width: "0%" });
    expect(divergingBar(0.5)).toEqual({ left: "50%", width: "25%" });
  });

  it("accepts chart outcomes only when the exact target has a saved actual", () => {
    const row = { forecast_date: "2026-12-08", actual_close: 100 } as Forecast;
    expect(matchedForecast({ ...row, outcome_status: "matched_completed_close" })).toBe(true);
    expect(matchedForecast({ ...row, outcome_status: "awaiting_completed_close" })).toBe(false);
    expect(matchedForecast({ ...row, outcome_status: "matched_completed_close", actual_close: null })).toBe(false);
    expect(matchedForecast({ ...row, outcome_status: "matched_completed_close", forecast_date: null })).toBe(false);
  });
});
