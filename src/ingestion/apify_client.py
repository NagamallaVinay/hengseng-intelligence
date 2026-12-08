"""Run a supervisor-approved Apify pilot with explicit spend and time limits."""

import http.client
import json
import re
from decimal import Decimal
from urllib.parse import urlencode


MAX_PILOT_CHARGE = Decimal("0.25")
MAX_PILOT_ITEMS = 100


def _request(token, method, path, body=None):
    connection = http.client.HTTPSConnection("api.apify.com", timeout=85)
    try:
        connection.request(method, path, body, {
            "Authorization": f"Bearer {token}", "Content-Type": "application/json",
        })
        with connection.getresponse() as response:
            if response.status not in (200, 201):
                raise RuntimeError(f"Apify HTTP {response.status}. Check Console before retrying.")
            return json.load(response)
    except (OSError, http.client.HTTPException, ValueError):
        raise RuntimeError("Apify request failed. Check Console before retrying.") from None
    finally:
        connection.close()


def run_actor(token, actor_id, actor_input, *, limit, max_charge, approval):
    if not token or not approval.strip():
        raise ValueError("an Apify token and supervisor approval reference are required")
    if not re.fullmatch(r"[\w.-]+(?:[~/][\w.-]+)?", actor_id, flags=re.ASCII):
        raise ValueError("invalid Apify actor ID")
    if not 1 <= limit <= MAX_PILOT_ITEMS or not max_charge.is_finite() or not 0 < max_charge <= MAX_PILOT_CHARGE:
        raise ValueError("pilot must cap results at 100 and the run at $0.25 or less")

    account = _request(token, "GET", "/v2/users/me").get("data", {})
    plan = account.get("plan") or {}
    cap = plan.get("maxMonthlyUsageUsd")
    if plan.get("monthlyBasePriceUsd") != 0 or type(cap) not in (int, float) or not 0 < cap <= 5:
        raise RuntimeError("the $5-or-lower free account cap could not be verified")

    actor = actor_id.replace("/", "~")
    options = urlencode({
        "maxTotalChargeUsd": format(max_charge, "f"),
        "maxItems": limit,
        "limit": limit,
        "timeout": 60,
        "restartOnError": "false",
    })
    records = _request(
        token, "POST", f"/v2/actors/{actor}/run-sync-get-dataset-items?{options}",
        json.dumps(actor_input),
    )
    if not isinstance(records, list):
        raise RuntimeError("Apify returned an unexpected dataset")
    return records[:limit]
