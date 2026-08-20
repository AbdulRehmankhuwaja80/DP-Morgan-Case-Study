"""
consume_transactions.py

Consumes transactions from the afr-transactions-raw topic and scores
them for anomalies using the same Isolation Forest logic already
verified in ingestion/fraud/scorer.py.

Design: the model is trained ONCE, on an initial warm-up buffer of
transactions, then reused (not retrained) for all subsequent scoring.
Retraining on every batch would make the model itself drift - the same
transaction could get a different anomaly score later just because
unrelated data flowed through in between, which isn't how real streaming
fraud detection works (models are trained periodically/offline, then
scored against continuously online). Feature engineering still uses a
rolling window (velocity/amount-ratio features need an account's recent
context), but the trained model stays fixed after warm-up.

Requires a running Kafka broker (see streaming/docker-compose.yml).

Usage:
    python -m streaming.consume_transactions --warmup-size 100 --window-size 200 --rescore-every 20
"""

import argparse

from ingestion.fraud.alerts import raise_alert
from ingestion.fraud.features import engineer_features, feature_matrix
from ingestion.fraud.scorer import score, train_scorer
from ingestion.s3_utils import timestamped_key, upload_json
from streaming.config import TOPIC_TRANSACTIONS_RAW
from streaming.kafka_utils import get_consumer


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--group-id", default="afr-fraud-consumer")
    parser.add_argument("--warmup-size", type=int, default=100,
                         help="Transactions to collect before training the model once")
    parser.add_argument("--window-size", type=int, default=200,
                         help="How many recent transactions to keep for feature context")
    parser.add_argument("--rescore-every", type=int, default=20,
                         help="Score newly-arrived transactions after this many messages")
    parser.add_argument("--contamination", type=float, default=0.04)
    args = parser.parse_args()

    print(f"Connecting to Kafka, subscribing to '{TOPIC_TRANSACTIONS_RAW}'...")
    consumer = get_consumer(TOPIC_TRANSACTIONS_RAW, args.group_id)

    buffer = []
    already_alerted = set()
    since_last_score = 0
    model = None

    print(f"Listening for transactions (Ctrl+C to stop). "
          f"Model trains once after {args.warmup_size} warm-up transactions...")
    try:
        for message in consumer:
            tx = message.value
            buffer.append(tx)
            buffer = buffer[-args.window_size:]
            since_last_score += 1

            if model is None:
                if len(buffer) < args.warmup_size:
                    continue
                # Train once, on the warm-up buffer, then never again this run.
                enriched = engineer_features(buffer)
                features = feature_matrix(enriched)
                model = train_scorer(features, contamination=args.contamination)
                print(f"[consumer] Model trained on {len(buffer)} warm-up transactions. "
                      f"Scoring continuously from here on.")
                since_last_score = 0
                continue

            if since_last_score >= args.rescore_every:
                since_last_score = 0
                enriched = engineer_features(buffer)  # recompute context features on current window
                features = feature_matrix(enriched)
                scored = score(model, features)  # score against the FIXED trained model
                for col in ["transaction_id", "account_id", "timestamp", "amount", "merchant_name", "country"]:
                    scored[col] = enriched[col].values

                new_flags = scored[
                    (scored["is_flagged"] == 1) & (~scored["transaction_id"].isin(already_alerted))
                ]
                alerts = []
                for _, row in new_flags.iterrows():
                    alerts.append(raise_alert(row))
                    already_alerted.add(row["transaction_id"])

                if alerts:
                    upload_json(
                        {"alert_count": len(alerts), "alerts": alerts},
                        timestamped_key("alerts/fraud"),
                    )

                print(f"[consumer] Buffer size {len(buffer)}, "
                      f"{len(new_flags)} new alert(s) this batch, "
                      f"{len(already_alerted)} total alerts so far")
    except KeyboardInterrupt:
        print("\nStopped by user.")
    finally:
        consumer.close()


if __name__ == "__main__":
    main()
