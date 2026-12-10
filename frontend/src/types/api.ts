export type Exchange = "HKEX" | "KRX";
export type ExchangeFilter = Exchange | "all";
export type SentimentLabel = "positive" | "neutral" | "negative";

export interface Sentiment {
  label: SentimentLabel;
  score: number;
  source_type: "news" | "social";
  published_at: string | null;
}

export interface Forecast {
  ticker: string;
  predicted_next_close: number;
  predicted_change_pct: number | null;
  predicted_direction: string | null;
  forecast_date: string | null;
  model_type: string | null;
  feature_variant: string | null;
  frozen_at_utc: string | null;
  model_uses_news_sentiment: boolean | null;
  model_uses_social_sentiment: boolean | null;
}

export interface Bar {
  trading_date: string;
  scheduled_close_at: string | null;
  close: number | null;
}

export interface Stock {
  ticker: string;
  name: string;
  exchange: Exchange;
  currency: string;
  timezone: string;
  latest_bar: Bar | null;
  news_sentiment: Sentiment | null;
  social_sentiment: Sentiment | null;
  forecast: Forecast | null;
}

export interface PriceSeries {
  ticker: string;
  points: { trading_date: string; close: number }[];
}

export interface Freshness {
  exchange: Exchange;
  timezone: string;
  latest_session: string | null;
  latest_scheduled_close_at: string | null;
  retrieved_at_utc: string | null;
}

export interface Overview {
  tracked_assets: number;
  exchanges: number;
  news_articles: number;
  assets_with_sentiment: number;
  freshness: Freshness[];
  market_series: PriceSeries[];
  stocks: Stock[];
}

export interface History {
  ticker: string;
  timezone: string;
  currency: string;
  bars: Bar[];
}

export interface DataSources {
  sources: {
    provider: string;
    status: string;
    detail: string;
    last_observed_at_utc: string | null;
  }[];
  assignment: { requirement: string; status: string }[];
}
