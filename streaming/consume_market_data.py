"""
consume_market_data.py

Consumes market data snapshots from afr-market-data-raw and, for each
one: stores the raw snapshot to S3, builds a demo feature vector (via
ingestion/feature_mapper.py's documented baseline approach - NOT derived
from the market data itself, see that module's docstring), invokes the
live SageMaker endpoint, and stores the tagged demo prediction. This is
the same logic as ingestion/run_pipeline.py's run_demo_pipeline(), just
triggered by streaming message arrival instead of a single direct call.

Requires a running Kafka broker (see streaming/docker-compose.yml).

Usage:
    python -m streaming.consume_market_data
"""

import argparse
from datetime import datetime, timezone

from ingestion.feature_mapper import build_demo_feature_vector
from ingestion.invoke_endpoint import invoke
from ingestion.s3_utils import timestamped_key, upload_json
from streaming.config import TOPIC_MARKET_DATA_RAW
from streaming.kafka_utils import get_consumer


def process_snapshot(source: str, snapshot: dict) -> None:
    print(f"[consumer] Processing {source} snapshot fetched at {snapshot.get('fetched_at')}")

    # Store raw, mirroring the S3 layout ingestion/fetch_*.py scripts used directly
    raw_key = timestamped_key(f"data/external/{source}")
    upload_json(snapshot, raw_key)

    # Build a demo feature vector (baseline profile, not derived from this snapshot)
    demo = build_demo_feature_vector({source: snapshot})
    prediction = invoke(demo["features"])

    result = {
        "is_demo": True,
        "warning": demo["warning"],
        "predicted_at": datetime.now(timezone.utc).isoformat(),
        "triggering_source": source,
        "features_used": demo["features"],
        "prediction": prediction,
        "market_context_snapshot": {source: snapshot},
    }
    result_key = timestamped_key("predictions/demo")
    upload_json(result, result_key)

    pred = prediction["predictions"][0]
    prob = prediction["risk_probabilities"][0]
    print(f"[consumer] Stored demo prediction (class={pred}, prob={prob:.3f}) from {source} trigger")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--group-id", default="afr-market-consumer")
    args = parser.parse_args()

    print(f"Connecting to Kafka, subscribing to '{TOPIC_MARKET_DATA_RAW}'...")
    consumer = get_consumer(TOPIC_MARKET_DATA_RAW, args.group_id)

    print("Listening for market data snapshots (Ctrl+C to stop)...")
    try:
        for message in consumer:
            source = message.key
            snapshot = message.value
            try:
                process_snapshot(source, snapshot)
            except Exception as e:
                print(f"[consumer] ERROR processing {source} snapshot: {e}")
    except KeyboardInterrupt:
        print("\nStopped by user.")
    finally:
        consumer.close()


if __name__ == "__main__":
    main()
