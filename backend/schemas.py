from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, FiniteFloat

Exchange = Literal["HKEX", "KRX"]
SourceType = Literal["news", "social"]
SentimentLabel = Literal["positive", "neutral", "negative"]


class Health(BaseModel):
    status: Literal["ok"] = "ok"


class Sentiment(BaseModel):
    label: SentimentLabel
    score: FiniteFloat = Field(ge=-1, le=1)
    source_type: SourceType
    published_at: datetime | None = None


class Forecast(BaseModel):
    ticker: str
    predicted_next_close: FiniteFloat
    predicted_change_pct: FiniteFloat | None = None
    predicted_direction: str | None = None
    forecast_date: date | None = None
    latest_completed_date: date | None = None
    forecast_cutoff_utc: datetime | None = None
    frozen_at_utc: datetime | None = None
    latest_completed_close: FiniteFloat | None = None
    input_cutoff_utc: datetime | None = None
    snapshot_id: str | None = None
    timing: str | None = None
    actual_close: FiniteFloat | None = None
    actual_observed_at_utc: datetime | None = None
    abs_error: FiniteFloat | None = None
    abs_percentage_error: FiniteFloat | None = None
    outcome_status: str | None = None
    support: FiniteFloat | None = None
    resistance: FiniteFloat | None = None
    model_type: str | None = None
    feature_variant: str | None = None
    model_uses_news_sentiment: bool | None = None
    model_uses_social_sentiment: bool | None = None


class Bar(BaseModel):
    trading_date: date
    scheduled_close_at: datetime | None = None
    retrieved_at_utc: datetime | None = None
    open: FiniteFloat | None = None
    high: FiniteFloat | None = None
    low: FiniteFloat | None = None
    close: FiniteFloat | None = None
    volume: FiniteFloat | None = None


class Coverage(BaseModel):
    news_mentions: int = 0
    social_mentions: int = 0
    news_scored: int = 0
    social_scored: int = 0
    aligned_news_rows: int | None = None
    aligned_social_rows: int | None = None


class Stock(BaseModel):
    ticker: str
    name: str
    exchange: Exchange
    currency: str
    timezone: str
    latest_bar: Bar | None
    news_sentiment: Sentiment | None
    social_sentiment: Sentiment | None
    forecast: Forecast | None
    price_change_pct: FiniteFloat | None = None
    position: str | None = None
    coverage: Coverage = Field(default_factory=Coverage)


class PricePoint(BaseModel):
    trading_date: date
    close: FiniteFloat


class PriceSeries(BaseModel):
    ticker: str
    points: list[PricePoint]


class ExchangeFreshness(BaseModel):
    exchange: Exchange
    timezone: str
    latest_session: date | None
    latest_scheduled_close_at: datetime | None
    retrieved_at_utc: datetime | None


class Overview(BaseModel):
    tracked_assets: int
    exchanges: int
    news_articles: int
    assets_with_sentiment: int
    freshness: list[ExchangeFreshness]
    market_series: list[PriceSeries]
    stocks: list[Stock]


class StockHistory(BaseModel):
    ticker: str
    timezone: str
    currency: str
    bars: list[Bar]


class Article(BaseModel):
    headline: str
    source: str | None = None
    url: str
    published_at: datetime | None
    sentiment: Sentiment | None


class StockSentiment(BaseModel):
    ticker: str
    news: Sentiment | None
    social: Sentiment | None
    coverage: Coverage = Field(default_factory=Coverage)


class ModelMetric(BaseModel):
    scope: str
    ticker: str | None = None
    variant: str
    model: str
    rows: int | None = None
    currency: str | None = None
    mape_pct: FiniteFloat | None = None
    mae: FiniteFloat | None = None
    rmse: FiniteFloat | None = None
    mae_pct_of_prior_close: FiniteFloat | None = None
    rmse_pct_of_prior_close: FiniteFloat | None = None
    direction_accuracy_pct: FiniteFloat | None = None
    mape_delta_vs_naive_pp: FiniteFloat | None = None


class ValidationResult(BaseModel):
    variant: str
    model: str
    validation_rows: int | None = None
    validation_mape_pct: FiniteFloat | None = None


class HoldoutPoint(BaseModel):
    ticker: str
    currency: str | None = None
    variant: str
    model: str
    trading_date: date
    target_available_at_utc: datetime | None = None
    target_next_close: FiniteFloat
    predicted_close: FiniteFloat


class ModelPerformance(BaseModel):
    selected_price_model: str | None
    metrics: list[ModelMetric]
    validation: list[ValidationResult] = Field(default_factory=list)
    holdout: list[HoldoutPoint] = Field(default_factory=list)
    selection_metric: str | None = None
    unavailable_variants: dict[str, str] = Field(default_factory=dict)


class DataSource(BaseModel):
    provider: str
    status: str
    detail: str
    last_observed_at_utc: datetime | None = None
    record_count: int = 0
    asset_count: int = 0
    exchanges: list[Exchange] = Field(default_factory=list)
    usage: str | None = None


class AssignmentItem(BaseModel):
    requirement: str
    status: str


class DataSources(BaseModel):
    sources: list[DataSource]
    assignment: list[AssignmentItem]
