export type Exchange = "HKEX" | "KRX";
export type ExchangeFilter = Exchange | "all";
export type SentimentLabel = "positive" | "neutral" | "negative";

export interface Sentiment {
  label: SentimentLabel;
  score: number;
  source_type: "news" | "social";
  published_at: string | null;
}

export interface Coverage {
  news_mentions: number;
  social_mentions: number;
  news_scored: number;
  social_scored: number;
  aligned_news_rows: number | null;
  aligned_social_rows: number | null;
}

export interface Forecast {
  ticker: string;
  predicted_next_close: number;
  predicted_change_pct: number | null;
  predicted_direction: string | null;
  forecast_date: string | null;
  model_type: string | null;
  feature_variant: string | null;
  latest_completed_date: string | null;
  latest_completed_close: number | null;
  forecast_cutoff_utc: string | null;
  input_cutoff_utc: string | null;
  snapshot_id: string | null;
  timing: string | null;
  actual_close: number | null;
  actual_observed_at_utc: string | null;
  abs_error: number | null;
  abs_percentage_error: number | null;
  outcome_status: string | null;
  support: number | null;
  resistance: number | null;
  frozen_at_utc: string | null;
  model_uses_news_sentiment: boolean | null;
  model_uses_social_sentiment: boolean | null;
}

export interface Bar {
  trading_date: string;
  scheduled_close_at: string | null;
  open: number | null;
  high: number | null;
  low: number | null;
  close: number | null;
  volume: number | null;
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
  coverage: Coverage;
  price_change_pct: number | null;
  position: string | null;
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
    record_count: number;
    asset_count: number;
    exchanges: Exchange[];
    usage: string | null;
  }[];
  assignment: { requirement: string; status: string }[];
}

export interface Article {
  headline: string;
  url: string;
  source: string | null;
  published_at: string | null;
  sentiment: Sentiment | null;
}

export interface StockSentiment {
  ticker: string;
  news: Sentiment | null;
  social: Sentiment | null;
  coverage: Coverage;
}

export interface ModelMetric {
  scope: string;
  variant: string;
  model: string;
  ticker: string | null;
  currency: string | null;
  rows: number | null;
  mape_pct: number | null;
  mae: number | null;
  rmse: number | null;
  mae_pct_of_prior_close: number | null;
  rmse_pct_of_prior_close: number | null;
  direction_accuracy_pct: number | null;
}

export interface HoldoutPoint {
  ticker: string;
  currency: string | null;
  variant: string;
  model: string;
  trading_date: string;
  target_available_at_utc: string | null;
  target_next_close: number;
  predicted_close: number;
}

export interface ModelPerformance {
  selected_price_model: string | null;
  selection_metric: string | null;
  unavailable_variants: Record<string, string>;
  metrics: ModelMetric[];
  validation: { model: string; variant: string; validation_rows: number | null; validation_mape_pct: number | null }[];
  holdout: HoldoutPoint[];
}
