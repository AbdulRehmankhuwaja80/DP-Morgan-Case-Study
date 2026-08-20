"""
alerts.py

Alerting for flagged transactions. Every alert always prints to console
and saves to S3 (alerts/fraud/), regardless of configuration. If
SNS_TOPIC_ARN is set in .env, each alert is ALSO published to that SNS
topic, which can email/SMS you in near-real-time - see
docs/fraud_detection_module.md for the exact setup commands.

If SNS isn't configured, alerts still work fully via console + S3 - SNS
publishing is additive, not required.
"""

from datetime import datetime, timezone

import boto3
import pandas as pd

from ingestion.config import AWS_REGION, SNS_TOPIC_ARN
from ingestion.s3_utils import upload_json, timestamped_key

_sns = boto3.client("sns", region_name=AWS_REGION)


def _publish_to_sns(alert: dict) -> None:
    if not SNS_TOPIC_ARN:
        return  # not configured - silently skip, console + S3 still happened

    subject = f"Fraud Alert: {alert['alert_id']}"[:100]  # SNS subject limit
    message = (
        f"Suspicious transaction flagged.\n\n"
        f"Alert ID: {alert['alert_id']}\n"
        f"Account: {alert['account_id']}\n"
        f"Amount: ${alert['amount']:.2f}\n"
        f"Merchant: {alert['merchant_name']}\n"
        f"Country: {alert['country']}\n"
        f"Timestamp: {alert['timestamp']}\n"
        f"Anomaly score: {alert['anomaly_score']:.3f}\n"
    )
    try:
        _sns.publish(TopicArn=SNS_TOPIC_ARN, Subject=subject, Message=message)
    except Exception as e:
        # Don't let a notification failure break the alerting pipeline -
        # the alert already printed and saved to S3 regardless.
        print(f"[alerts] WARNING: SNS publish failed: {e}")


def raise_alert(transaction_row: pd.Series) -> dict:
    alert = {
        "alert_id": f"ALERT-{transaction_row['transaction_id'][:8]}",
        "raised_at": datetime.now(timezone.utc).isoformat(),
        "transaction_id": transaction_row["transaction_id"],
        "account_id": transaction_row["account_id"],
        "timestamp": str(transaction_row["timestamp"]),
        "amount": float(transaction_row["amount"]),
        "merchant_name": transaction_row["merchant_name"],
        "country": transaction_row["country"],
        "anomaly_score": float(transaction_row["anomaly_score"]),
    }
    print(
        f"[ALERT] {alert['alert_id']} - account {alert['account_id']} - "
        f"${alert['amount']:.2f} at {alert['merchant_name']} "
        f"(anomaly_score={alert['anomaly_score']:.3f})"
    )
    _publish_to_sns(alert)
    return alert


def raise_alerts_for_flagged(scored_df: pd.DataFrame, store_to_s3: bool = True) -> list:
    flagged = scored_df[scored_df["is_flagged"] == 1].sort_values("anomaly_score", ascending=False)
    alerts = [raise_alert(row) for _, row in flagged.iterrows()]

    if alerts and store_to_s3:
        key = timestamped_key("alerts/fraud")
        upload_json({"alert_count": len(alerts), "alerts": alerts}, key)

    return alerts
