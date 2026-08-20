"""
config.py

Central place all ingestion scripts read settings from. Everything comes
from environment variables (or a local .env file loaded via python-dotenv)
- never hardcoded, per spec section 3's rule against embedding credentials
in source code.

Copy .env.example to .env at the project root and fill in real values.
.env is git-ignored (see .gitignore) so keys never get committed.
"""

import os

from dotenv import load_dotenv

load_dotenv()  # no-op if .env doesn't exist; safe to call in Lambda/CI too


def _require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise EnvironmentError(
            f"Required environment variable '{name}' is not set. "
            f"Copy .env.example to .env and fill it in, or export it "
            f"in your shell/notebook environment."
        )
    return value


# --- AWS ---
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
S3_BUCKET = os.environ.get("S3_BUCKET", "ai-financial-risk-platform-632630731119")
SAGEMAKER_ENDPOINT_NAME = os.environ.get("SAGEMAKER_ENDPOINT_NAME", "afr-risk-endpoint-v4")

# --- RDS (data warehouse) ---
# Set after creating the RDS instance - see docs/rds_warehouse.md for the
# exact CLI commands. Required by spark/transform_to_rds.py and
# ml/src/train_from_rds.py.
RDS_HOST = os.environ.get("RDS_HOST")
RDS_PORT = os.environ.get("RDS_PORT", "5432")
RDS_DB_NAME = os.environ.get("RDS_DB_NAME", "afr_warehouse")
RDS_USERNAME = os.environ.get("RDS_USERNAME", "afradmin")
RDS_PASSWORD = os.environ.get("RDS_PASSWORD")

# --- External API keys ---
# FRED: free key from https://fred.stlouisfed.org/docs/api/api_key.html
FRED_API_KEY = os.environ.get("FRED_API_KEY")  # required only by fetch_fred.py

# Exchange rate: free key from https://www.exchangerate-api.com/
EXCHANGERATE_API_KEY = os.environ.get("EXCHANGERATE_API_KEY")  # required only by fetch_exchange_rate.py

# Yahoo Finance: the `yfinance` library used here does not require an API
# key for basic quote data. If you switch to a keyed provider (e.g. a
# RapidAPI-hosted Yahoo Finance endpoint), read that key from
# RAPIDAPI_YAHOO_KEY instead and adjust fetch_yahoo_finance.py accordingly.
RAPIDAPI_YAHOO_KEY = os.environ.get("RAPIDAPI_YAHOO_KEY")  # optional, unused by default

# --- SNS (fraud alert notifications) ---
# Set after creating an SNS topic and subscribing your email - see
# docs/fraud_detection_module.md for the exact CLI commands. Leave blank
# to disable notifications (alerts still print to console + save to S3).
SNS_TOPIC_ARN = os.environ.get("SNS_TOPIC_ARN")
