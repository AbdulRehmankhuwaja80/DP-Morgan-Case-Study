"""
transform_market_data_to_rds.py

Local PySpark job that transforms the RAW market API snapshots already
sitting in S3 (data/external/yahoo/, data/external/fred/,
data/external/exchange_rate/ - written by ingestion/run_pipeline.py or
the streaming producers) into structured tables in RDS.

This is a better fit for the "Data Transformation" pipeline stage than
re-processing the Kaggle dataset: the Kaggle CSV is already cleaned and
already trained the live SageMaker model (transform_to_rds.py handles
that path if you want it in the warehouse too, but it's not duplicating
new work). The market snapshots, by contrast, have never been
transformed at all until now - they're raw nested JSON.

Why flatten in plain Python before handing off to Spark, rather than
having Spark infer the JSON schema directly: the raw snapshots have
dynamically-keyed nested objects (e.g. tickers."^GSPC", tickers."^DJI") -
ticker symbols containing "^" are awkward/fragile to reference via
Spark's struct dot-notation, and the set of keys isn't guaranteed
identical across every snapshot. Flattening with plain Python first
avoids that fragility entirely, then Spark takes over for the actual
transformation and RDS write - same pragmatic pattern as
transform_to_rds.py downloading to local disk instead of fighting the
S3A connector.

Requires:
  pip install pyspark psycopg2-binary boto3
  RDS_HOST, RDS_PORT, RDS_DB_NAME, RDS_USERNAME, RDS_PASSWORD in .env

Usage:
    python spark/transform_market_data_to_rds.py --bucket ai-financial-risk-platform-632630731119
"""

import argparse
import json
import sys
from pathlib import Path

import boto3
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import DoubleType, StringType, StructField, StructType, TimestampType

# Allow running this script directly (python spark/transform_market_data_to_rds.py)
# without needing -m or a pre-configured PYTHONPATH - Python only puts this
# file's own directory (spark/) on sys.path by default, not the project
# root, so the sibling `ingestion` package wouldn't otherwise be found.
sys.path.insert(0, str(Path(__file__).parent.parent))

from ingestion.config import RDS_DB_NAME, RDS_HOST, RDS_PASSWORD, RDS_PORT, RDS_USERNAME

_s3 = boto3.client("s3")


def _list_and_load_snapshots(bucket: str, prefix: str) -> list:
    """Downloads and parses every JSON snapshot under a given S3 prefix."""
    paginator = _s3.get_paginator("list_objects_v2")
    snapshots = []
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if not key.endswith(".json"):
                continue
            body = _s3.get_object(Bucket=bucket, Key=key)["Body"].read()
            snapshots.append(json.loads(body))
    return snapshots


def flatten_yahoo(snapshots: list) -> list:
    rows = []
    for snap in snapshots:
        fetched_at = snap.get("fetched_at")
        for ticker, values in snap.get("tickers", {}).items():
            rows.append({
                "fetched_at": fetched_at,
                "ticker": ticker,
                "last_price": values.get("last_price"),
                "previous_close": values.get("previous_close"),
                "day_high": values.get("day_high"),
                "day_low": values.get("day_low"),
                "year_high": values.get("year_high"),
                "year_low": values.get("year_low"),
            })
    return rows


def flatten_fred(snapshots: list) -> list:
    rows = []
    for snap in snapshots:
        fetched_at = snap.get("fetched_at")
        for series_id, values in snap.get("series", {}).items():
            rows.append({
                "fetched_at": fetched_at,
                "series_id": series_id,
                "description": values.get("description"),
                "observation_date": values.get("date"),
                "value": values.get("value"),
            })
    return rows


def flatten_exchange_rate(snapshots: list) -> list:
    rows = []
    for snap in snapshots:
        fetched_at = snap.get("fetched_at")
        base_currency = snap.get("base_currency")
        for currency, rate in snap.get("rates", {}).items():
            rows.append({
                "fetched_at": fetched_at,
                "base_currency": base_currency,
                "currency": currency,
                "rate": rate,
            })
    return rows


YAHOO_SCHEMA = StructType([
    StructField("fetched_at", StringType()),
    StructField("ticker", StringType()),
    StructField("last_price", DoubleType()),
    StructField("previous_close", DoubleType()),
    StructField("day_high", DoubleType()),
    StructField("day_low", DoubleType()),
    StructField("year_high", DoubleType()),
    StructField("year_low", DoubleType()),
])

FRED_SCHEMA = StructType([
    StructField("fetched_at", StringType()),
    StructField("series_id", StringType()),
    StructField("description", StringType()),
    StructField("observation_date", StringType()),
    StructField("value", StringType()),  # FRED returns values as strings (e.g. "." for missing)
])

EXCHANGE_RATE_SCHEMA = StructType([
    StructField("fetched_at", StringType()),
    StructField("base_currency", StringType()),
    StructField("currency", StringType()),
    StructField("rate", DoubleType()),
])


def transform_and_write(spark, rows: list, schema: StructType, table_name: str, jdbc_url: str, properties: dict) -> int:
    if not rows:
        print(f"No rows to write for '{table_name}' - skipping (no raw snapshots found in S3 yet).")
        return 0

    df = spark.createDataFrame(rows, schema=schema)
    # Real Spark-side transformation: parse the ISO timestamp string into
    # an actual timestamp type, and tag when this transform ran.
    df = df.withColumn("fetched_at", F.to_timestamp("fetched_at"))
    df = df.withColumn("transformed_at", F.current_timestamp())

    df.write.jdbc(url=jdbc_url, table=table_name, mode="append", properties=properties)
    count = df.count()
    print(f"Wrote {count} rows to RDS table '{table_name}'")
    return count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bucket", required=True)
    args = parser.parse_args()

    missing = [name for name, val in [
        ("RDS_HOST", RDS_HOST), ("RDS_DB_NAME", RDS_DB_NAME),
        ("RDS_USERNAME", RDS_USERNAME), ("RDS_PASSWORD", RDS_PASSWORD),
    ] if not val]
    if missing:
        raise EnvironmentError(
            f"Missing required RDS environment variables: {missing}. "
            f"Set them in .env - see docs/rds_warehouse.md."
        )

    print("Loading raw snapshots from S3...")
    yahoo_snapshots = _list_and_load_snapshots(args.bucket, "data/external/yahoo/")
    fred_snapshots = _list_and_load_snapshots(args.bucket, "data/external/fred/")
    exchange_snapshots = _list_and_load_snapshots(args.bucket, "data/external/exchange_rate/")
    print(f"Found {len(yahoo_snapshots)} Yahoo, {len(fred_snapshots)} FRED, "
          f"{len(exchange_snapshots)} exchange rate snapshots")

    if not (yahoo_snapshots or fred_snapshots or exchange_snapshots):
        print(
            "No raw market snapshots found in S3 yet. Run "
            "'python -m ingestion.run_pipeline' at least once first."
        )
        return

    spark = (
        SparkSession.builder
        .appName("afr-transform-market-data")
        .master("local[*]")
        .config("spark.jars.packages", "org.postgresql:postgresql:42.7.3")
        .getOrCreate()
    )

    jdbc_url = f"jdbc:postgresql://{RDS_HOST}:{RDS_PORT}/{RDS_DB_NAME}"
    properties = {"user": RDS_USERNAME, "password": RDS_PASSWORD, "driver": "org.postgresql.Driver"}

    print("Flattening and transforming...")
    transform_and_write(spark, flatten_yahoo(yahoo_snapshots), YAHOO_SCHEMA, "market_yahoo", jdbc_url, properties)
    transform_and_write(spark, flatten_fred(fred_snapshots), FRED_SCHEMA, "market_fred", jdbc_url, properties)
    transform_and_write(spark, flatten_exchange_rate(exchange_snapshots), EXCHANGE_RATE_SCHEMA, "market_exchange_rate", jdbc_url, properties)

    spark.stop()
    print("Done.")


if __name__ == "__main__":
    main()
