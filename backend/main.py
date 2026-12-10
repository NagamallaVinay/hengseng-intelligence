from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Path, Query
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import schemas as api
from .research import Research, forecast_record


def get_research():
    return Research()


router = APIRouter(prefix="/api")
Data = Annotated[Research, Depends(get_research)]
Ticker = Annotated[str, Path(pattern=r"^[A-Za-z0-9]{1,12}\.[A-Za-z]{2,4}$")]
Exchange = Annotated[api.Exchange | None, Query()]


def known_ticker(ticker, research):
    ticker = ticker.upper()
    if ticker not in research.stocks:
        raise HTTPException(status_code=404, detail="Stock is outside the tracked universe.")
    return ticker


@router.get("/health")
def health() -> api.Health:
    return api.Health()


@router.get("/overview")
def overview(data: Data, exchange: Exchange = None) -> api.Overview:
    return data.overview(exchange)


@router.get("/stocks")
def stocks(data: Data, exchange: Exchange = None, q: Annotated[str, Query(max_length=80)] = "") -> list[api.Stock]:
    return [data.stock(ticker) for ticker in data.tickers(exchange, q)]


@router.get("/stocks/{ticker}")
def stock(ticker: Ticker, data: Data) -> api.Stock:
    return data.stock(known_ticker(ticker, data))


@router.get("/stocks/{ticker}/history")
def history(ticker: Ticker, data: Data, limit: Annotated[int, Query(ge=1, le=1000)] = 250) -> api.StockHistory:
    return data.history(known_ticker(ticker, data), limit)


@router.get("/stocks/{ticker}/news")
def news(ticker: Ticker, data: Data, limit: Annotated[int, Query(ge=1, le=100)] = 30) -> list[api.Article]:
    return data.articles(known_ticker(ticker, data), limit)


@router.get("/sentiment")
def sentiment(data: Data, exchange: Exchange = None) -> list[api.StockSentiment]:
    rows = [data.stock(ticker) for ticker in data.tickers(exchange)]
    return [api.StockSentiment(ticker=row.ticker, news=row.news_sentiment, social=row.social_sentiment, coverage=row.coverage) for row in rows]


@router.get("/forecasts")
def forecasts(data: Data, exchange: Exchange = None, include_ledger: bool = False) -> list[api.Forecast]:
    if include_ledger:
        return data.forecast_ledger(exchange)
    return [
        record for ticker in data.tickers(exchange)
        if (record := forecast_record(data.forecast_rows.get(ticker, {}))) is not None
    ]


@router.get("/model-performance")
def model_performance(
    data: Data, ticker: Annotated[str | None, Query(pattern=r"^[A-Za-z0-9]{1,12}\.[A-Za-z]{2,4}$")] = None,
) -> api.ModelPerformance:
    return data.model_performance(known_ticker(ticker, data) if ticker is not None else None)


@router.get("/data-sources")
def data_sources(data: Data) -> api.DataSources:
    return data.data_sources()


app = FastAPI(title="HengSeng Intelligence API", version="0.1.0", docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"], www_redirect=False)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[f"http://{host}:{port}" for host in ("127.0.0.1", "localhost") for port in (5173, 4173)],
    allow_methods=["GET"],
    allow_headers=["Accept"],
)
app.include_router(router)
