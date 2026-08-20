# Local Kafka Streaming Layer (`streaming/`)

## Why local, not Amazon MSK

Amazon MSK is a managed Kafka cluster that bills continuously - roughly
$50-150+/month even when idle, since it's a running cluster, not a
per-use service like Lambda or SNS. For a portfolio/learning project,
running Kafka locally via Docker demonstrates the exact same
architectural pattern (decoupled producers/consumers, a durable message
log, independent scaling of ingestion vs. processing) at zero ongoing
cost. If this needs to become a real MSK deployment later, the
producer/consumer code here doesn't change - only `KAFKA_BOOTSTRAP_SERVERS`
in `.env` would need to point at the MSK cluster's broker endpoints
instead of `localhost:9092`.

## What's actually verified vs. what needs your machine

**Verified without a live broker** (by running the actual functions
locally, not just reading the code):
- All five `streaming/` modules import cleanly with no errors
- The `kafka` import correctly resolves to the real `kafka-python`
  library, not our own `streaming/` package (this was a genuine risk -
  naming our folder `kafka/` would have caused it to shadow the library,
  the same class of bug we hit earlier with the `sagemaker` SDK)
- The "train once, then reuse a frozen model" pattern in
  `consume_transactions.py`: confirmed that scoring identical data twice
  against the same trained model produces identical scores, and that the
  frozen model correctly scores a growing window without silently
  retraining
- Kafka message keys are decoded back to strings, so market snapshots
  land under clean S3 prefixes such as `data/external/yahoo_finance/`
  instead of byte-string prefixes.

**NOT yet verified - genuinely untested until you run it:**
- Whether the Docker container actually starts and Kafka becomes
  reachable on your machine (Docker requires elevated access on this
  Windows machine)
- Whether `kafka-python`'s actual network client successfully connects,
  produces, and consumes against a real broker (only import-level checks
  were possible without one)
- End-to-end behavior: produce → consume → score → alert, running for
  real

This is different from the fraud detection module (`ingestion/fraud/`),
which was fully exercised end-to-end with real data before being handed
over. Treat this streaming layer as a first cut that needs real testing
on your side - expect to hit at least one setup issue, and send me
whatever error comes up.

## Setup

Requires Docker Desktop running.

```bash
# 1. Start the local Kafka broker
docker compose -f streaming/docker-compose.yml up -d

# 2. Wait ~15-20 seconds for it to fully start, then verify it's healthy
docker compose -f streaming/docker-compose.yml ps
docker compose -f streaming/docker-compose.yml logs kafka --tail 20

# 3. Install the Python client
pip install kafka-python
```

## Running the transaction (fraud) stream

In one terminal, start the consumer first (it needs to be listening
before transactions arrive, and it needs a 100-transaction warm-up
buffer before it starts scoring):
```bash
python -m streaming.consume_transactions --warmup-size 100 --window-size 200 --rescore-every 20
```

In a second terminal, start producing transactions:
```bash
python -m streaming.produce_transactions --count 500 --delay 0.05
```

Watch the consumer terminal - after the first 100 transactions arrive,
it trains once, then starts printing alert batches as flagged
transactions come in. Alerts go through the exact same
`ingestion/fraud/alerts.py` as the batch pipeline - console + S3, and
email via SNS if `SNS_TOPIC_ARN` is set in `.env`.

## Running the market data stream

Consumer:
```bash
python -m streaming.consume_market_data
```

Producer (single fetch, or `--interval 300` to poll every 5 minutes):
```bash
python -m streaming.produce_market_data --interval 300
```

Each snapshot the producer publishes gets picked up by the consumer,
stored to S3, turned into a demo feature vector, sent to
`afr-risk-endpoint-v4`, and the result stored - same demo-path logic as
`ingestion/run_pipeline.py`, just event-driven instead of a single script
run.

## Stopping

```bash
docker compose -f streaming/docker-compose.yml down
```

Add `-v` to also delete the stored Kafka data volume if you want a
completely clean slate next time.
