"""
produce_market_data.py

Fetches from Yahoo Finance, FRED, and the exchange rate API (reusing the
exact fetch functions already verified in ingestion/) and publishes each
snapshot to the afr-market-data-raw Kafka topic, instead of writing
straight to S3. This decouples "data arrived" from "data got processed" -
consume_market_data.py handles the S3 storage + prediction step
separately, so either side can be scaled or restarted independently.

Requires a running Kafka broker (see streaming/docker-compose.yml).

Usage:
    python -m streaming.produce_market_data
    # or run on a loop with --interval to simulate periodic polling:
    python -m streaming.produce_market_data --interval 300
"""

import argparse
import time

from ingestion.fetch_exchange_rate import fetch_exchange_snapshot
from ingestion.fetch_fred import fetch_fred_snapshot
from ingestion.fetch_yahoo_finance import fetch_yahoo_snapshot, validate_snapshot
from streaming.config import TOPIC_MARKET_DATA_RAW
from streaming.kafka_utils import get_producer


def publish_once(producer):
    print("Fetching Yahoo Finance...")
    yahoo = fetch_yahoo_snapshot()
    validate_snapshot(yahoo)
    producer.send(TOPIC_MARKET_DATA_RAW, key="yahoo_finance", value=yahoo)

    print("Fetching FRED...")
    fred = fetch_fred_snapshot()
    producer.send(TOPIC_MARKET_DATA_RAW, key="fred", value=fred)

    print("Fetching exchange rate...")
    exch = fetch_exchange_snapshot()
    producer.send(TOPIC_MARKET_DATA_RAW, key="exchange_rate", value=exch)

    producer.flush()
    print(f"Published 3 snapshots to '{TOPIC_MARKET_DATA_RAW}'.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--interval", type=int, default=0,
                         help="Seconds between fetch cycles. 0 = run once and exit.")
    args = parser.parse_args()

    producer = get_producer()

    if args.interval <= 0:
        publish_once(producer)
    else:
        print(f"Polling every {args.interval}s (Ctrl+C to stop)...")
        try:
            while True:
                publish_once(producer)
                time.sleep(args.interval)
        except KeyboardInterrupt:
            print("\nStopped by user.")

    producer.close()


if __name__ == "__main__":
    main()
