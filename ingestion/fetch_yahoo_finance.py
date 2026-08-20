"""
fetch_yahoo_finance.py

Pulls current market snapshot data via the `yfinance` library, which wraps
Yahoo Finance's public endpoints and does not require an API key for basic
quote data. Stores the raw response to S3 under data/external/yahoo/.

This is MARKET data (equity/index prices) - see feature_mapper.py's module
docstring for why this cannot be turned into individual credit-risk
features directly.
"""

from datetime import datetime, timezone
from pathlib import Path

import yfinance as yf

from ingestion.s3_utils import upload_json, timestamped_key

DEFAULT_TICKERS = ["^GSPC", "^DJI", "^IXIC"]  # S&P 500, Dow, Nasdaq
YFINANCE_CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache" / "yfinance"

YFINANCE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
yf.set_tz_cache_location(str(YFINANCE_CACHE_DIR))


def fetch_yahoo_snapshot(tickers: list = None) -> dict:
    tickers = tickers or DEFAULT_TICKERS
    snapshot = {
        "source": "yahoo_finance",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "tickers": {},
    }

    for ticker in tickers:
        t = yf.Ticker(ticker)
        info = t.fast_info  # lightweight, avoids full .info scrape
        snapshot["tickers"][ticker] = {
            "last_price": getattr(info, "last_price", None),
            "previous_close": getattr(info, "previous_close", None),
            "day_high": getattr(info, "day_high", None),
            "day_low": getattr(info, "day_low", None),
            "year_high": getattr(info, "year_high", None),
            "year_low": getattr(info, "year_low", None),
        }

    return snapshot


def validate_snapshot(snapshot: dict) -> None:
    """Fails loudly on empty/malformed data rather than silently proceeding."""
    if not snapshot.get("tickers"):
        raise ValueError("Yahoo Finance snapshot has no ticker data - aborting.")
    for ticker, values in snapshot["tickers"].items():
        if values.get("last_price") is None:
            raise ValueError(f"Yahoo Finance snapshot missing last_price for {ticker}.")


def fetch_and_store(tickers: list = None) -> str:
    snapshot = fetch_yahoo_snapshot(tickers)
    validate_snapshot(snapshot)
    key = timestamped_key("data/external/yahoo")
    return upload_json(snapshot, key)


if __name__ == "__main__":
    uri = fetch_and_store()
    print(f"Stored Yahoo Finance snapshot at {uri}")
