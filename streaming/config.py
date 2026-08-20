"""
config.py

Kafka connection settings and topic names. Bootstrap server defaults to
localhost:9092, matching the port exposed by streaming/docker-compose.yml.
Override via KAFKA_BOOTSTRAP_SERVERS in .env if you point this at a
different broker later (e.g. a real MSK cluster).
"""

import os

from dotenv import load_dotenv

load_dotenv()

KAFKA_BOOTSTRAP_SERVERS = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")

TOPIC_TRANSACTIONS_RAW = "afr-transactions-raw"
TOPIC_MARKET_DATA_RAW = "afr-market-data-raw"
