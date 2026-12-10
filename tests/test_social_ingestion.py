import json
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import pandas as pd
import pytest

from src.ingestion import apify_client, price_ingestion, social_ingestion
from src.ingestion.common import load_stocks


STOCK = load_stocks()["0700.HK"]
NOW = pd.Timestamp("2026-12-08T12:00:00Z")
CONFIG = {
    "source": "fixture",
    "permission_reference": "test fixture",
    "schema_reference": "test fixture",
    "actor_id": "fixture",
    "source_timezone": "Asia/Hong_Kong",
    "fields": {
        "post_id": "id", "post_text": "text", "published_at_utc": "time",
        "collected_at_utc": "observed", "likes": "likes", "views": "views",
        "source_url": "url", "replies": "comments", "shares": "shares", "actor_run_id": "run",
    },
    "input_fields": {"symbols": "codes", "keywords": "terms", "start": "window_start_utc", "max": "limit"},
}


def test_normalize_maps_terms_filters_time_and_keeps_earliest_observation():
    record = {
        "id": "001", "text": "$700 fixture", "time": "2026-12-08 14:30",
        "observed": "2026-12-08T07:00:00Z", "likes": 0, "views": "1,024",
        "url": "https://example.test/1", "comments": 0, "run": "0002",
    }
    records = [
        {**record, "observed": "2026-12-08T08:00:00Z", "likes": 42},
        record,
        {**record, "id": "ambiguous", "text": "700 without a cashtag"},
        {**record, "id": "old", "time": "2026-11-10T12:00:00Z"},
        {**record, "id": "future", "time": "2026-12-10T12:00:00Z"},
        {**record, "id": "no-observation", "observed": None},
        {**record, "id": "local", "url": None, "text": "騰訊消息"},
    ]
    output = social_ingestion.normalize_posts(records, STOCK, CONFIG, NOW)
    assert output.post_id.tolist() == ["001", "local"]
    assert output.published_at_utc.iloc[0] == pd.Timestamp("2026-12-08T06:30:00Z")
    assert output.likes.tolist() == [0, 0]
    assert output.views.tolist() == [1024, 1024]
    assert output.reposts.isna().all() and output.author_followers.isna().all()
    assert output.replies.tolist() == [0, 0] and output.shares.isna().all()
    assert output.company_name.tolist() == ["Tencent", "Tencent"]
    assert output.actor_run_id.tolist() == ["0002", "0002"]
    assert output.collection_method.unique().tolist() == ["authorized_export"]
    assert output.permission_reference.unique().tolist() == ["test fixture"]
    assert pd.isna(output.source_url.iloc[1])
    published = output.published_at_utc.iloc[0]
    assert social_ingestion.normalize_posts(records, STOCK, CONFIG, NOW, window_end=published).empty
    in_window = social_ingestion.normalize_posts(
        records, STOCK, CONFIG, NOW, window_end=published + pd.Timedelta(seconds=1)
    )
    assert in_window.collected_at_utc.iloc[0] > published


def test_actor_configuration_and_cache(tmp_path, monkeypatch):
    inputs = social_ingestion.actor_input(CONFIG, STOCK, NOW, 25)
    assert inputs["symbols"] == ["0700"] and "$0700" in inputs["keywords"] and inputs["max"] == 25
    calls = []

    def fetch(*args, **kwargs):
        calls.append((args, kwargs))
        return [{
            "id": "001", "text": "Tencent fixture", "url": "https://example.test/1",
            "time": (pd.Timestamp.now(tz="UTC") - pd.Timedelta(hours=1)).isoformat(),
        }]

    monkeypatch.setattr(social_ingestion, "run_actor", fetch)
    output = social_ingestion.ingest(
        STOCK, CONFIG, tmp_path, token="fixture", approval="fixture", max_charge=Decimal(".05")
    )
    cached = social_ingestion.ingest(STOCK, CONFIG, tmp_path)
    assert len(calls) == 1 and len(output) == 1
    assert cached.post_id.tolist() == ["001"] and cached.likes.isna().all()
    assert cached.collection_method.tolist() == ["apify"]
    assert cached.actor_id.tolist() == ["fixture"] and cached.actor_run_id.isna().all()
    assert cached.collected_at_utc.tolist() == [output.collected_at_utc.iloc[0].isoformat().replace("T", " ")]


def test_export_is_offline_and_requires_permission(tmp_path, monkeypatch):
    path = tmp_path / "input.json"
    path.write_text(json.dumps([]), encoding="utf-8")
    monkeypatch.setattr(social_ingestion, "run_actor", lambda *a, **k: pytest.fail("unexpected network"))
    with pytest.raises(ValueError, match="permission"):
        social_ingestion.ingest(STOCK, {**CONFIG, "permission_reference": ""}, tmp_path, export=path)
    output = social_ingestion.ingest(STOCK, CONFIG, tmp_path, export=path)
    assert output.empty and output.columns.tolist() == social_ingestion.FIELDS


def test_actor_checks_approval_budget_and_free_plan(monkeypatch):
    calls = []
    plan = {"monthlyBasePriceUsd": 19, "maxMonthlyUsageUsd": 5}

    def request(_token, method, path, body=None):
        calls.append((method, path, body))
        return {"data": {"plan": plan}} if method == "GET" else []

    monkeypatch.setattr(apify_client, "_request", request)
    with pytest.raises(ValueError, match="approval"):
        apify_client.run_actor("test", "fixture", {}, limit=25, max_charge=Decimal(".05"), approval="")
    with pytest.raises(ValueError, match="cap"):
        apify_client.run_actor("test", "fixture", {}, limit=25, max_charge=Decimal("1"), approval="test")
    assert not calls
    with pytest.raises(RuntimeError, match="cap"):
        apify_client.run_actor("test", "fixture", {}, limit=25, max_charge=Decimal(".05"), approval="test")
    assert [method for method, _, _ in calls] == ["GET"]
    plan["monthlyBasePriceUsd"] = 0
    apify_client.run_actor("test", "fixture", {}, limit=25, max_charge=Decimal(".05"), approval="test")
    options = parse_qs(urlsplit(calls[-1][1]).query)
    assert options["maxTotalChargeUsd"] == ["0.05"] and options["limit"] == ["25"]


@pytest.mark.parametrize("exchange,eligible", [("HKEX", "16:00"), ("KRX", "15:00")])
def test_price_sessions_reject_intraday_and_same_day_snapshots(exchange, eligible):
    frame = pd.DataFrame({
        "trading_date": ["2026-12-08"] * 4 + ["2026-12-06"],
        "retrieved_at_utc": [
            "2026-12-08T06:00Z", "2026-12-08T09:00Z", f"2026-12-08T{eligible}Z",
            "invalid", "2026-12-08T21:00Z",
        ],
    })
    assert price_ingestion.completed_prices(frame, exchange).index.tolist() == [2]
