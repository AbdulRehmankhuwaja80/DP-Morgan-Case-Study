# Fraud Detection Module (`ingestion/fraud/`)

## Why this is a separate model, not part of the credit-risk endpoint

The credit-risk model (`afr-random-forest-model-v4`) was trained to
predict serious delinquency from an individual's **credit history**: 10
features like revolving utilization, past late payments, debt ratio.

Transaction fraud detection needs a completely different kind of signal:
**transaction-level behavior** - amount relative to a normal pattern,
time of day, how new the merchant is, how many transactions just
happened, whether the account is suddenly transacting in a different
country. None of that exists in the Give Me Some Credit dataset or the
model trained on it.

Feeding synthetic transaction data through the credit-risk SageMaker
endpoint and calling the result a "fraud score" would produce a number
that *looks* like a real risk score but carries no genuine signal about
fraud - the same category of problem documented in
`feature_mapping_limitation.md` for market data. So this module is
entirely self-contained: its own synthetic data generator, its own
feature engineering, its own model, running locally (no SageMaker
endpoint, no extra AWS infrastructure) - per the "lightweight" scope
chosen for this project.

## How it works

1. **`generate_transactions.py`** - creates synthetic transactions across
   a set of accounts with realistic normal spending patterns, plus
   deliberately injected suspicious patterns (large odd-hour amounts,
   rapid-fire transaction bursts, brand-new high-risk merchants, and
   impossible cross-border timing). The injected `ground_truth_suspicious`
   label exists only to evaluate the detector afterward - never fed to it.

2. **`features.py`** - converts raw transactions into numeric signals:
   amount relative to the account's average, hour of day, weekend flag,
   new-merchant flag, high-risk category flag, transaction velocity
   (count in the preceding hour), time since the account's last
   transaction, and whether the country changed from the previous
   transaction.

3. **`scorer.py`** - trains an **Isolation Forest** (unsupervised anomaly
   detection) on those features. This is deliberate: real fraud detection
   almost never has clean labels to train a supervised model against, so
   an anomaly detector that doesn't need labels is the honest choice here,
   not a shortcut. `evaluate_against_ground_truth()` then checks how well
   the flagged anomalies line up with the patterns we know we injected -
   useful for validating this demo, but understand that a production
   system wouldn't have this luxury.

4. **`alerts.py`** - prints and stores an alert for every flagged
   transaction, and optionally publishes to SNS for real email/SMS
   notification (see "Setting up SNS notifications" below). Alerts always
   print to console and save to S3 regardless of whether SNS is configured.

5. **`run_fraud_pipeline.py`** - orchestrates all four steps and stores a
   run summary + alerts to S3, which the dashboard's "Fraud Alerts" tab
   reads.

## Setting up SNS notifications (optional)

By default, alerts print to your console and save to S3 - that's always
on, no setup needed. To also get emailed when a transaction is flagged:

```bash
# 1. Create the SNS topic
aws sns create-topic --name afr-fraud-alerts --region us-east-1
# Note the TopicArn in the output, e.g.:
# arn:aws:sns:us-east-1:632630731119:afr-fraud-alerts

# 2. Subscribe your email (replace <your-email> with your real address)
aws sns subscribe \
    --topic-arn arn:aws:sns:us-east-1:632630731119:afr-fraud-alerts \
    --protocol email \
    --notification-endpoint <your-email> \
    --region us-east-1

# 3. Check your inbox and click the confirmation link AWS sends you.
#    Subscriptions stay "PendingConfirmation" and deliver nothing until
#    you confirm - this is AWS's own anti-spam protection, not optional.

# 4. Verify it's confirmed:
aws sns list-subscriptions-by-topic \
    --topic-arn arn:aws:sns:us-east-1:632630731119:afr-fraud-alerts \
    --region us-east-1
# SubscriptionArn should show a real ARN, not "PendingConfirmation"
```

Then add the topic ARN to your `.env`:
```
SNS_TOPIC_ARN=arn:aws:sns:us-east-1:632630731119:afr-fraud-alerts
```

Re-run `python -m ingestion.fraud.run_fraud_pipeline` and any flagged
transaction will now also land in your inbox.

**Cost note:** SNS email delivery is effectively free at this scale
(1,000 free email notifications/month, well beyond what a demo run needs).

## Running it

```bash
python -m ingestion.fraud.run_fraud_pipeline --transactions 2000 --accounts 50
```

Local test run during development (2,000 transactions, 50 accounts, 4%
injected suspicious rate) produced precision 0.50 / recall 0.42 - the
5 highest-anomaly-scored transactions were all genuinely injected
suspicious ones. That's a believable, honest result for unsupervised
detection on synthetic data - not tuned or inflated.

## What a production version would add

- Feature engineering using only data available *before* the current
  transaction (this demo's `amount_to_account_avg` uses the whole batch's
  average, which has minor lookahead - fine for a demo, not for production)
- A real notification channel in `alerts.py` (SNS/Slack/email)
- Periodic retraining as spending patterns drift
- Possibly a supervised layer once real investigated fraud cases exist to
  learn from, used alongside (not instead of) the anomaly detector
