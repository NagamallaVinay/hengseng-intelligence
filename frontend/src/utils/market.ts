import type { PriceSeries, Stock } from "@/types/api";

export function filterStocks(stocks: Stock[], query: string) {
  const needle = query.trim().toLocaleLowerCase();
  return stocks.filter((stock) => `${stock.ticker} ${stock.name}`.toLocaleLowerCase().includes(needle));
}

export type StockSort = "name" | "ticker" | "exchange" | "close" | "sentiment" | "forecast" | "change" | "priceChange" | "mentions" | "news" | "social" | "direction" | "availability";

const directionRank: Record<string, number> = { up: 3, bullish: 3, neutral: 2, flat: 2, down: 1, bearish: 1 };

const valueFor: Record<StockSort, (stock: Stock) => string | number | null> = {
  priceChange: (stock) => stock.price_change_pct,
  mentions: (stock) => stock.coverage.news_mentions + stock.coverage.social_mentions,
  news: (stock) => stock.coverage.news_mentions,
  social: (stock) => stock.coverage.social_mentions,
  direction: (stock) => directionRank[stock.forecast?.predicted_direction ?? ""] ?? null,
  availability: (stock) => Number(Boolean(stock.forecast)),
  name: (stock) => stock.name,
  ticker: (stock) => stock.ticker,
  exchange: (stock) => stock.exchange,
  close: (stock) => stock.latest_bar?.close ?? null,
  sentiment: (stock) => stock.news_sentiment?.score ?? null,
  forecast: (stock) => stock.forecast?.predicted_next_close ?? null,
  change: (stock) => stock.forecast?.predicted_change_pct ?? null,
};

export function sortStocks(stocks: Stock[], key: StockSort, descending: boolean) {
  return [...stocks].sort((a, b) => {
    const first = valueFor[key](a);
    const second = valueFor[key](b);
    if (first === null || second === null) return Number(first === null) - Number(second === null);
    const order = typeof first === "number" && typeof second === "number"
      ? first - second
      : String(first).localeCompare(String(second));
    return (descending ? -order : order) || a.ticker.localeCompare(b.ticker);
  });
}

export function indexSeries(series: PriceSeries[], limit: number) {
  return series.flatMap(({ ticker, points }) => {
    const visible = points.slice(-limit);
    const base = visible[0]?.close;
    if (!base) return [];
    return [{ ticker, data: visible.map(({ trading_date, close }) => ({ time: trading_date, value: close / base * 100 })) }];
  });
}

export function price(value: number | null | undefined, currency: string) {
  return value == null ? "Unavailable" : new Intl.NumberFormat("en", {
    style: "currency", currency, currencyDisplay: "code",
  }).format(value);
}

export function signed(value: number, digits = 2) {
  return new Intl.NumberFormat("en", {
    minimumFractionDigits: digits, maximumFractionDigits: digits, signDisplay: "exceptZero",
  }).format(value);
}

export function session(value: string | null | undefined) {
  if (!value) return "Unavailable";
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric", month: "short", year: "numeric", timeZone: "UTC",
  }).format(new Date(value));
}

export function localTime(value: string | null, timeZone: string) {
  if (!value) return "Unavailable";
  return new Intl.DateTimeFormat("en-GB", {
    dateStyle: "medium", timeStyle: "short", timeZone,
  }).format(new Date(value));
}

export function utcTime(value: string | null | undefined) {
  return value ? `${localTime(value, "UTC")} UTC` : "Unavailable";
}

export function percent(value: number | null | undefined) {
  return value == null ? "Unavailable" : `${signed(value)}%`;
}

export function modelName(model: string | null | undefined) {
  switch (model) {
    case "naive": return "Prior-close baseline";
    case "ridge": return "Ridge";
    case "random_forest": return "Random Forest";
    default: return model ?? "Unavailable";
  }
}
