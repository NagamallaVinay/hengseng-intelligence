import { describe, expect, it } from "vitest";
import { parseTheme, resolveTheme } from "@/hooks/theme";
import type { Stock } from "@/types/api";
import { filterStocks, indexSeries, price, sortStocks } from "./market";

function stock(ticker: string, close: number | null): Stock {
  return {
    ticker, name: ticker === "0700.HK" ? "Tencent" : "Example", exchange: "HKEX",
    currency: "HKD", timezone: "Asia/Hong_Kong",
    latest_bar: { trading_date: "2026-12-07", scheduled_close_at: null, open: null, high: null, low: null, volume: null, close },
    news_sentiment: null, social_sentiment: null, forecast: null, price_change_pct: null, position: null,
    coverage: { news_mentions: 0, social_mentions: 0, news_scored: 0, social_scored: 0,
      aligned_news_rows: null, aligned_social_rows: null },
  };
}

describe("market presentation", () => {
  it("finds tickers with leading zeros and names case-insensitively", () => {
    const rows = [stock("0700.HK", 50), stock("0005.HK", null)];
    expect(filterStocks(rows, "  TENCENT ")).toEqual(rows.slice(0, 1));
    expect(filterStocks(rows, "0005")).toEqual(rows.slice(1));
  });

  it("sorts real zero values ahead of missing data and does not mutate the source", () => {
    const rows = [stock("0700.HK", null), stock("0005.HK", 0), stock("1211.HK", 100)];
    expect(sortStocks(rows, "close", false).map(({ ticker }) => ticker)).toEqual(["0005.HK", "1211.HK", "0700.HK"]);
    expect(sortStocks(rows, "close", true).map(({ ticker }) => ticker)).toEqual(["1211.HK", "0005.HK", "0700.HK"]);
    expect(rows[0].ticker).toBe("0700.HK");
    expect(price(0, "HKD")).toContain("0.00");
    expect(price(null, "HKD")).toBe("Unavailable");
  });

  it("ranks neutral news ahead of unavailable news and combines saved mentions", () => {
    const absent = stock("0005.HK", null);
    const neutral = stock("0700.HK", 50);
    neutral.news_sentiment = { label: "neutral", score: 0, source_type: "news", published_at: null };
    neutral.coverage.social_mentions = 3;
    absent.coverage.news_mentions = 2;
    expect(sortStocks([absent, neutral], "sentiment", true)).toEqual([neutral, absent]);
    expect(sortStocks([absent, neutral], "mentions", true)).toEqual([neutral, absent]);
  });

  it("indexes the selected saved window to its first close without filling missing sessions", () => {
    expect(indexSeries([{ ticker: "0700.HK", points: [
      { trading_date: "2026-12-03", close: 4 },
      { trading_date: "2026-12-04", close: 8 },
      { trading_date: "2026-12-07", close: 9 },
    ] }], 2)).toEqual([{ ticker: "0700.HK", data: [
      { time: "2026-12-04", value: 100 }, { time: "2026-12-07", value: 112.5 },
    ] }]);
  });
});

describe("theme preferences", () => {
  it("defaults invalid settings to System and honors explicit overrides", () => {
    expect(parseTheme("invalid")).toBe("system");
    expect(resolveTheme(parseTheme(null), true)).toBe("dark");
    expect(resolveTheme(parseTheme("system"), false)).toBe("light");
    expect(resolveTheme(parseTheme("light"), true)).toBe("light");
    expect(resolveTheme(parseTheme("dark"), false)).toBe("dark");
  });
});
