"""
produce_transactions.py

Publishes synthetic transactions to the afr-transactions-raw Kafka topic,
one at a time with a small delay, to simulate transactions arriving in
real time rather than all at once. Reuses the exact same generator
already verified in ingestion/fraud/generate_transactions.py - Kafka is
just the transport here, not new generation logic.

Requires a running Kafka broker (see streaming/docker-compose.yml).

Usage:
    python -m streaming.produce_transactions --count 200 --delay 0.1
"""

import argparse
import time

from ingestion.fraud.generate_transactions import generate_transactions
from streaming.config import TOPIC_TRANSACTIONS_RAW
from streaming.kafka_utils import get_producer


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--accounts", type=int, default=20)
    parser.add_argument("--count", type=int, default=200)
    parser.add_argument("--suspicious-rate", type=float, default=0.04)
    parser.add_argument("--seed", type=int, default=None, help="Omit for a different batch each run")
    parser.add_argument("--delay", type=float, default=0.1, help="Seconds between messages")
    args = parser.parse_args()

    transactions = generate_transactions(
        args.accounts, args.count, args.suspicious_rate, args.seed or int(time.time())
    )

    print(f"Connecting to Kafka and publishing {len(transactions)} transactions "
          f"to '{TOPIC_TRANSACTIONS_RAW}'...")
    producer = get_producer()

    for i, tx in enumerate(transactions):
        producer.send(TOPIC_TRANSACTIONS_RAW, key=tx["account_id"], value=tx)
        if (i + 1) % 50 == 0:
            print(f"  Published {i + 1}/{len(transactions)}")
        time.sleep(args.delay)

    producer.flush()
    producer.close()
    print(f"Done. Published {len(transactions)} transactions.")


if __name__ == "__main__":
    main()
