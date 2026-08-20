"""
fetch_exchange_rate.py

Pulls current currency exchange rates from exchangerate-api.com. Requires
EXCHANGERATE_API_KEY (free tier available at https://www.exchangerate-api.com/).

Stores raw response to S3 under data/external/exchange_rate/.

This is CURRENCY market data - see feature_mapper.py's module docstring
for why this cannot be turned into individual credit-risk features
directly.
"""

from datetime import datetime, timezone

import requests

from ingestion.config import EXCHANGERATE_API_KEY
from ingestion.s3_utils import upload_json, timestamped_key

BASE_CURRENCY = "USD"
TRACKED_CURRENCIES = ["EUR", "GBP", "JPY", "PKR", "CNY"]


def fetch_exchange_snapshot() -> dict:
    if not EXCHANGERATE_API_KEY:
        raise EnvironmentError(
            "EXCHANGERATE_API_KEY is not set. Get a free key at "
            "https://www.exchangerate-api.com/ and set it in your .env file."
        )

    url = f"https://v6.exchangerate-api.com/v6/{EXCHANGERATE_API_KEY}/latest/{BASE_CURRENCY}"
    resp = requests.get(url, timeout=15)
    resp.raise_for_status()
    data = resp.json()

    if data.get("result") != "success":
        raise ValueError(f"Exchange rate API returned an error: {data}")

    rates = data.get("conversion_rates", {})
    snapshot = {
        "source": "exchange_rate_api",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "base_currency": BASE_CURRENCY,
        "rates": {cur: rates.get(cur) for cur in TRACKED_CURRENCIES if cur in rates},
    }

    missing = [cur for cur in TRACKED_CURRENCIES if cur not in rates]
    if missing:
        print(f"[fetch_exchange_rate] WARNING: API response missing rates for {missing}")

    return snapshot


def fetch_and_store() -> str:
    snapshot = fetch_exchange_snapshot()
    key = timestamped_key("data/external/exchange_rate")
    return upload_json(snapshot, key)


if __name__ == "__main__":
    uri = fetch_and_store()
    print(f"Stored exchange rate snapshot at {uri}")
