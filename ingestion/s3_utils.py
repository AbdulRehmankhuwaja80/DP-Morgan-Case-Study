"""
s3_utils.py

Small helpers for reading/writing JSON to S3, used by every ingestion
script and by run_pipeline.py. Centralized here so bucket/region config
only lives in one place (config.py).
"""

import json
from datetime import datetime, timezone

import boto3

from ingestion.config import AWS_REGION, S3_BUCKET

_s3 = boto3.client("s3", region_name=AWS_REGION)


def upload_json(data: dict, key: str) -> str:
    """Uploads a dict as pretty-printed JSON to s3://S3_BUCKET/key. Returns the S3 URI."""
    body = json.dumps(data, indent=2, default=str).encode("utf-8")
    _s3.put_object(Bucket=S3_BUCKET, Key=key, Body=body, ContentType="application/json")
    uri = f"s3://{S3_BUCKET}/{key}"
    print(f"[s3_utils] Uploaded {uri}")
    return uri


def download_json(key: str) -> dict:
    """Downloads and parses a JSON object from s3://S3_BUCKET/key."""
    obj = _s3.get_object(Bucket=S3_BUCKET, Key=key)
    return json.loads(obj["Body"].read())


def list_keys(prefix: str) -> list:
    """Lists all object keys under a given prefix (handles pagination)."""
    keys = []
    paginator = _s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=S3_BUCKET, Prefix=prefix):
        for obj in page.get("Contents", []):
            keys.append(obj["Key"])
    return keys


def timestamped_key(prefix: str, suffix: str = "json") -> str:
    """Builds a key like 'prefix/2026-08-10T12-30-00Z.json' for a raw/result dump."""
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ")
    return f"{prefix}/{ts}.{suffix}"
