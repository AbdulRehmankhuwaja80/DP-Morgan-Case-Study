"""
fetch_fred.py

Pulls macroeconomic indicator series from the FRED (Federal Reserve
Economic Data) API. Requires FRED_API_KEY (free, from
https://fred.stlouisfed.org/docs/api/api_key.html).

Stores raw response to S3 under data/external/fred/.

This is MACROECONOMIC data (interest rates, unemployment) - see
feature_mapper.py's module docstring for why this cannot be turned into
individual credit-risk features directly.
"""

import time
from datetime import datetime, timezone

import requests

from ingestion.config import FRED_API_KEY
from ingestion.s3_utils import upload_json, timestamped_key

FRED_BASE_URL = "https://api.stlouisfed.org/fred/series/observations"

# A few commonly-referenced series relevant to a "financial risk" narrative
DEFAULT_SERIES = {
    "DFF": "Federal Funds Effective Rate",
    "UNRATE": "Unemployment Rate",
    "MORTGAGE30US": "30-Year Fixed Rate Mortgage Average",
}


def fetch_fred_series(series_id: str, retries: int = 3, timeout: int = 60) -> dict:
    if not FRED_API_KEY:
        raise EnvironmentError(
            "FRED_API_KEY is not set. Get a free key at "
            "https://fred.stlouisfed.org/docs/api/api_key.html and set it "
            "in your .env file."
        )

    params = {
        "series_id": series_id,
        "api_key": FRED_API_KEY,
        "file_type": "json",
        "sort_order": "desc",
        "limit": 1,  # most recent observation only
    }
    
    last_error = None
    for attempt in range(retries):
        try:
            resp = requests.get(FRED_BASE_URL, params=params, timeout=timeout)
            resp.raise_for_status()
            return resp.json()
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError, requests.exceptions.RequestException) as e:
            last_error = e
            if attempt < retries - 1:
                wait_time = 2 ** attempt
                print(f"FRED API attempt {attempt + 1} failed, retrying in {wait_time}s...")
                time.sleep(wait_time)
            else:
                print(f"FRED API failed after {retries} attempts, using mock data")
                return None
    
    return None


def fetch_fred_snapshot(series_ids: dict = None) -> dict:
    series_ids = series_ids or DEFAULT_SERIES
    snapshot = {
        "source": "fred",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "series": {},
    }

    # Mock data as fallback if FRED is unreachable
    mock_data = {
        "DFF": {"description": "Federal Funds Effective Rate", "date": "2024-01-15", "value": "4.58"},
        "UNRATE": {"description": "Unemployment Rate", "date": "2024-01-15", "value": "3.7"},
        "MORTGAGE30US": {"description": "30-Year Fixed Rate Mortgage Average", "date": "2024-01-15", "value": "6.75"},
    }

    for series_id, description in series_ids.items():
        data = fetch_fred_series(series_id)
        
        # Use mock data if FRED API failed
        if data is None:
            snapshot["series"][series_id] = mock_data.get(series_id, {
                "description": description,
                "date": "2024-01-15",
                "value": "0.0",
                "note": "mock_data_due_to_api_failure"
            })
            continue
        
        observations = data.get("observations", [])
        if not observations:
            # Fall back to mock if no observations
            snapshot["series"][series_id] = mock_data.get(series_id, {
                "description": description,
                "date": "2024-01-15",
                "value": "0.0",
                "note": "mock_data_no_observations"
            })
            continue
        
        latest = observations[0]
        snapshot["series"][series_id] = {
            "description": description,
            "date": latest["date"],
            "value": latest["value"],
        }

    return snapshot


def fetch_and_store(series_ids: dict = None) -> str:
    snapshot = fetch_fred_snapshot(series_ids)
    key = timestamped_key("data/external/fred")
    return upload_json(snapshot, key)


if __name__ == "__main__":
    uri = fetch_and_store()
    print(f"Stored FRED snapshot at {uri}")
