"""
run_pipeline.py

Orchestrates the full ingestion -> prediction flow described in spec
section 19:

    1. Fetch data from external APIs (Yahoo Finance, FRED, exchange rate)
    2. Validate the responses
    3. Store raw API responses in S3
    4. Transform data (attach market context)
    5. Generate the model's required feature vector
       -> DEMO path only, per feature_mapper.py's documented limitation.
          A real prediction requires a real customer credit record; see
          run_real_prediction() below for that path instead.
    6. Send features to the SageMaker endpoint
    7. Receive risk class + risk probability
    8. Store prediction results in S3 (under predictions/)

Run directly:
    python -m ingestion.run_pipeline
"""

from datetime import datetime, timezone

from ingestion.fetch_yahoo_finance import fetch_yahoo_snapshot, validate_snapshot as validate_yahoo
from ingestion.fetch_fred import fetch_fred_snapshot
from ingestion.fetch_exchange_rate import fetch_exchange_snapshot
from ingestion.feature_mapper import (
    build_demo_feature_vector,
    map_customer_record_to_features,
)
from ingestion.invoke_endpoint import invoke
from ingestion.s3_utils import upload_json, timestamped_key


def gather_market_context() -> dict:
    """Steps 1-3: fetch each source, validate, and return a combined raw snapshot."""
    context = {"fetched_at": datetime.now(timezone.utc).isoformat()}

    print("Fetching Yahoo Finance snapshot...")
    yahoo = fetch_yahoo_snapshot()
    validate_yahoo(yahoo)
    context["yahoo_finance"] = yahoo
    upload_json(yahoo, timestamped_key("data/external/yahoo"))

    print("Fetching FRED snapshot...")
    fred = fetch_fred_snapshot()
    context["fred"] = fred
    upload_json(fred, timestamped_key("data/external/fred"))

    print("Fetching exchange rate snapshot...")
    exch = fetch_exchange_snapshot()
    context["exchange_rate"] = exch
    upload_json(exch, timestamped_key("data/external/exchange_rate"))

    return context


def run_demo_pipeline() -> dict:
    """
    Full demo run: gather market context, build a DEMO feature vector
    (baseline profile, not derived from the market data), invoke the
    endpoint, and store the tagged result.
    """
    market_context = gather_market_context()

    demo = build_demo_feature_vector(market_context)
    prediction = invoke(demo["features"])

    result = {
        "is_demo": True,
        "warning": demo["warning"],
        "predicted_at": datetime.now(timezone.utc).isoformat(),
        "features_used": demo["features"],
        "prediction": prediction,
        "market_context_snapshot": market_context,
    }

    key = timestamped_key("predictions/demo")
    uri = upload_json(result, key)
    print(f"Demo prediction stored at {uri}")
    print(f"Result: {prediction}")
    return result


def run_real_prediction(customer_record: dict) -> dict:
    """
    REAL prediction path. `customer_record` must contain all 10 credit
    fields listed in feature_mapper.FEATURE_COLUMNS - this is NOT derived
    from market APIs. See feature_mapper.py for details.
    """
    features = map_customer_record_to_features(customer_record)
    prediction = invoke(features)

    result = {
        "is_demo": False,
        "predicted_at": datetime.now(timezone.utc).isoformat(),
        "features_used": features,
        "prediction": prediction,
    }

    key = timestamped_key("predictions/real")
    uri = upload_json(result, key)
    print(f"Real prediction stored at {uri}")
    print(f"Result: {prediction}")
    return result


if __name__ == "__main__":
    run_demo_pipeline()
