"""
generate_transaction_lambda.py

AWS Lambda handler. Runs on an EventBridge schedule (every 3 minutes) and
generates ONE synthetic transaction per invocation, storing it to S3
under transactions/lambda/.

Deliberately dependency-free (only the Python standard library + boto3,
which is built into every Lambda runtime) - no numpy, no pandas, so
there's no Lambda layer to build or package version to match against
AWS's runtime. This is a real simplification versus
ingestion/fraud/generate_transactions.py (which uses numpy for smoother
distributions), traded off deliberately to keep deployment simple.

Limitation worth knowing: because each Lambda invocation is stateless (no
memory of prior invocations), this can only inject SINGLE-transaction
suspicious patterns (an oddly large amount at an odd hour, or a brand-new
high-risk merchant). It cannot inject the multi-transaction patterns the
batch generator can (rapid-fire bursts, impossible cross-border timing),
since those require comparing against a account's transaction history.
ingestion/fraud/score_lambda_transactions.py's Isolation Forest can still
compute velocity/gap features across whatever's accumulated in S3, so
those signals aren't lost entirely - just not deliberately injected here.

Deploy: see docs/lambda_transaction_generator.md for the exact CLI
commands (IAM role, zip, create-function, EventBridge schedule).
"""

import json
import os
import random
import uuid
from datetime import datetime, timezone

import boto3

S3_PREFIX = "transactions/lambda"

MERCHANT_CATEGORIES = [
    "groceries", "dining", "utilities", "entertainment",
    "travel", "electronics", "jewelry", "cash_advance",
]
HIGH_RISK_CATEGORIES = ["electronics", "jewelry", "cash_advance"]

# Fixed account pool - stateless invocations can't build profiles
# dynamically the way the batch generator does, so these are hardcoded.
ACCOUNT_PROFILES = {
    "ACCT-0001": {"typical_amount": 120.0, "home_country": "US"},
    "ACCT-0002": {"typical_amount": 45.0, "home_country": "GB"},
    "ACCT-0003": {"typical_amount": 300.0, "home_country": "DE"},
    "ACCT-0004": {"typical_amount": 80.0, "home_country": "PK"},
    "ACCT-0005": {"typical_amount": 220.0, "home_country": "SG"},
    "ACCT-0006": {"typical_amount": 60.0, "home_country": "AE"},
    "ACCT-0007": {"typical_amount": 150.0, "home_country": "US"},
    "ACCT-0008": {"typical_amount": 90.0, "home_country": "GB"},
    "ACCT-0009": {"typical_amount": 275.0, "home_country": "DE"},
    "ACCT-0010": {"typical_amount": 130.0, "home_country": "PK"},
}

SUSPICIOUS_ROLL_RATE = 0.15  # ~15% of invocations produce a flagged-style transaction

_s3 = boto3.client("s3")


def _build_transaction() -> dict:
    account_id = random.choice(list(ACCOUNT_PROFILES.keys()))
    profile = ACCOUNT_PROFILES[account_id]
    now = datetime.now(timezone.utc)
    is_suspicious = random.random() < SUSPICIOUS_ROLL_RATE

    if is_suspicious:
        pattern = random.choice(["large_amount_odd_hour", "new_merchant_high_amount"])
        if pattern == "large_amount_odd_hour":
            now = now.replace(hour=random.randint(1, 4))
            amount = round(profile["typical_amount"] * random.uniform(6, 12), 2)
            category = random.choice(MERCHANT_CATEGORIES)
            merchant = f"{category}_{random.randint(1, 20)}"
            is_new_merchant = False
        else:  # new_merchant_high_amount
            category = random.choice(HIGH_RISK_CATEGORIES)
            merchant = f"{category}_new_{random.randint(100, 999)}"
            amount = round(profile["typical_amount"] * random.uniform(4, 8), 2)
            is_new_merchant = True
    else:
        pattern = None
        category = random.choice(MERCHANT_CATEGORIES)
        merchant = f"{category}_{random.randint(1, 20)}"
        amount = round(max(1.0, random.gauss(profile["typical_amount"], profile["typical_amount"] * 0.3)), 2)
        is_new_merchant = random.random() < 0.1

    return {
        "transaction_id": str(uuid.uuid4()),
        "account_id": account_id,
        "timestamp": now.isoformat(),
        "amount": amount,
        "merchant_category": category,
        "merchant_name": merchant,
        "is_new_merchant": is_new_merchant,
        "country": profile["home_country"],
        "ground_truth_suspicious": is_suspicious,
        "ground_truth_pattern": pattern,
        "generated_by": "lambda",
    }


def lambda_handler(event, context):
    bucket = os.environ["S3_BUCKET"]  # required - fail loudly if not configured
    transaction = _build_transaction()

    ts_for_key = transaction["timestamp"].replace(":", "-")
    key = f"{S3_PREFIX}/{ts_for_key}-{transaction['transaction_id'][:8]}.json"

    _s3.put_object(
        Bucket=bucket,
        Key=key,
        Body=json.dumps(transaction).encode("utf-8"),
        ContentType="application/json",
    )

    print(f"Generated transaction {transaction['transaction_id']} for "
          f"{transaction['account_id']} -> s3://{bucket}/{key}")

    return {
        "statusCode": 200,
        "body": json.dumps({"stored_key": key, "transaction_id": transaction["transaction_id"]}),
    }
