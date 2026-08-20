"""
transform_to_rds.py

Local PySpark job (no EMR, no cluster, no AWS Spark billing) that:
  1. Downloads the raw Kaggle CSV from S3 to local disk
  2. Loads it into Spark and cleans/transforms it (same logic as
     ml/src/preprocessing.py, reimplemented in Spark DataFrame operations)
  3. Splits into train/test (stratified by target)
  4. Writes both tables into RDS via JDBC

Why download to local disk first instead of having Spark read S3
directly (s3a://): this project's earlier flight-quality-pipeline work
hit real, time-consuming Spark/cloud-storage-connector version conflicts
using the Hadoop-native S3A connector. Downloading via boto3 first and
having Spark read a local file sidesteps that entire class of problem -
same fix that worked before, applied here deliberately.

Requires:
  pip install pyspark psycopg2-binary boto3
  RDS_HOST, RDS_PORT, RDS_DB_NAME, RDS_USERNAME, RDS_PASSWORD in .env
  (see docs/rds_warehouse.md for how to create the RDS instance itself)

Usage:
    python spark/transform_to_rds.py --bucket ai-financial-risk-platform-632630731119
"""

import argparse
import os
import sys
from pathlib import Path

import boto3
from pyspark.sql import SparkSession
from pyspark.sql import functions as F

# Allow running this script directly without -m or a pre-configured
# PYTHONPATH - see transform_market_data_to_rds.py for why this is needed.
sys.path.insert(0, str(Path(__file__).parent.parent))

from ingestion.config import RDS_DB_NAME, RDS_HOST, RDS_PASSWORD, RDS_PORT, RDS_USERNAME

FEATURE_COLUMNS = [
    "RevolvingUtilizationOfUnsecuredLines", "age",
    "NumberOfTime30-59DaysPastDueNotWorse", "DebtRatio", "MonthlyIncome",
    "NumberOfOpenCreditLinesAndLoans", "NumberOfTimes90DaysLate",
    "NumberRealEstateLoansOrLines", "NumberOfTime60-89DaysPastDueNotWorse",
    "NumberOfDependents",
]
TARGET_COLUMN = "SeriousDlqin2yrs"


def download_raw_csv(bucket: str, key: str, local_path: str) -> str:
    s3 = boto3.client("s3")
    s3.download_file(bucket, key, local_path)
    print(f"Downloaded s3://{bucket}/{key} -> {local_path}")
    return local_path


def clean(spark, local_csv_path: str):
    df = spark.read.csv(local_csv_path, header=True, inferSchema=True)

    # Drop Kaggle's unnamed index column, if present
    unnamed_cols = [c for c in df.columns if c.startswith("_c0") or c.startswith("Unnamed")]
    if unnamed_cols:
        df = df.drop(*unnamed_cols)

    for col in FEATURE_COLUMNS:
        text_col = F.trim(F.col(col).cast("string"))
        cleaned_col = F.when(text_col.isin("", "NA"), None).otherwise(text_col)
        df = df.withColumn(col, cleaned_col.cast("double"))
    df = df.withColumn(TARGET_COLUMN, F.col(TARGET_COLUMN).cast("string").cast("int"))

    # MonthlyIncome: median imputation (matches ml/src/preprocessing.py's reasoning)
    income_median = df.approxQuantile("MonthlyIncome", [0.5], 0.001)[0]
    df = df.fillna({"MonthlyIncome": income_median})

    # NumberOfDependents: missing usually means zero
    df = df.fillna({"NumberOfDependents": 0})

    # age: drop invalid zero-age rows rather than imputing
    df = df.filter(F.col("age") > 0)

    # Clip extreme outliers at the 99.5th percentile (data entry errors, not real values)
    for col in ["DebtRatio", "RevolvingUtilizationOfUnsecuredLines"]:
        cap = df.approxQuantile(col, [0.995], 0.001)[0]
        df = df.withColumn(col, F.when(F.col(col) > cap, cap).otherwise(F.col(col)))

    return df


def stratified_split(df, test_fraction: float = 0.2, seed: int = 42):
    """Splits each class separately at the same ratio, then unions -
    approximates sklearn's stratify=y behavior in plain Spark."""
    class0 = df.filter(F.col(TARGET_COLUMN) == 0)
    class1 = df.filter(F.col(TARGET_COLUMN) == 1)

    train0, test0 = class0.randomSplit([1 - test_fraction, test_fraction], seed=seed)
    train1, test1 = class1.randomSplit([1 - test_fraction, test_fraction], seed=seed)

    train = train0.union(train1)
    test = test0.union(test1)
    return train, test


def write_to_rds(df, table_name: str, jdbc_url: str, properties: dict) -> None:
    df.write.jdbc(url=jdbc_url, table=table_name, mode="overwrite", properties=properties)
    print(f"Wrote {df.count()} rows to RDS table '{table_name}'")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--raw-key", default="data/raw/GiveMeSomeCredit-training.csv")
    parser.add_argument("--local-tmp", default="raw_credit_data.csv")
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

    download_raw_csv(args.bucket, args.raw_key, args.local_tmp)

    spark = (
        SparkSession.builder
        .appName("afr-transform-to-rds")
        .master("local[*]")
        .config("spark.jars.packages", "org.postgresql:postgresql:42.7.3")
        .getOrCreate()
    )

    print("Cleaning and transforming...")
    df = clean(spark, args.local_tmp)
    print(f"Cleaned row count: {df.count()}")

    print("Splitting train/test (stratified)...")
    train, test = stratified_split(df)
    print(f"Train: {train.count()}, Test: {test.count()}")

    jdbc_url = f"jdbc:postgresql://{RDS_HOST}:{RDS_PORT}/{RDS_DB_NAME}"
    properties = {"user": RDS_USERNAME, "password": RDS_PASSWORD, "driver": "org.postgresql.Driver"}

    print(f"Writing to RDS at {RDS_HOST}...")
    write_to_rds(train, "credit_train", jdbc_url, properties)
    write_to_rds(test, "credit_test", jdbc_url, properties)

    spark.stop()
    os.remove(args.local_tmp)
    print("Done. Local temp CSV cleaned up.")


if __name__ == "__main__":
    main()
