"""
run_fraud_pipeline.py

Orchestrates the full fraud-detection demo:
  1. Generate synthetic transactions (with injected suspicious patterns)
  2. Engineer features and score with the Isolation Forest
  3. Raise alerts for flagged transactions
  4. Evaluate detection quality against the injected ground truth
  5. Store results to S3

This is a SEPARATE, self-contained pipeline from the credit-risk model -
it never calls afr-risk-endpoint-v4. See ingestion/fraud/scorer.py's
module docstring for why transaction fraud needs its own model.

Usage:
    python -m ingestion.fraud.run_fraud_pipeline --transactions 2000
"""

import argparse
from datetime import datetime, timezone

from ingestion.fraud.generate_transactions import generate_transactions
from ingestion.fraud.scorer import evaluate_against_ground_truth, run_full_scoring
from ingestion.fraud.alerts import raise_alerts_for_flagged
from ingestion.s3_utils import upload_json, timestamped_key


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--accounts", type=int, default=50)
    parser.add_argument("--transactions", type=int, default=2000)
    parser.add_argument("--suspicious-rate", type=float, default=0.04)
    parser.add_argument("--contamination", type=float, default=0.04)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--no-s3", action="store_true", help="Skip S3 storage, print only")
    args = parser.parse_args()

    print(f"Generating {args.transactions} synthetic transactions across {args.accounts} accounts...")
    transactions = generate_transactions(
        args.accounts, args.transactions, args.suspicious_rate, args.seed
    )

    print("Engineering features and scoring with Isolation Forest...")
    model, scored = run_full_scoring(transactions, contamination=args.contamination)

    n_flagged = int(scored["is_flagged"].sum())
    print(f"Flagged {n_flagged}/{len(scored)} transactions ({n_flagged/len(scored):.1%})")

    print("\nRaising alerts for flagged transactions...")
    alerts = raise_alerts_for_flagged(scored, store_to_s3=not args.no_s3)
    print(f"Raised {len(alerts)} alerts")

    print("\nEvaluating against injected ground truth (demo-only validation)...")
    eval_result = evaluate_against_ground_truth(scored)
    print(f"Precision: {eval_result['precision']:.3f}")
    print(f"Recall:    {eval_result['recall']:.3f}")
    print(f"F1-score:  {eval_result['f1_score']:.3f}")
    print(f"Confusion matrix: {eval_result['confusion_matrix']}")

    if not args.no_s3:
        summary = {
            "run_at": datetime.now(timezone.utc).isoformat(),
            "n_transactions": len(scored),
            "n_flagged": n_flagged,
            "n_alerts": len(alerts),
            "evaluation": eval_result,
        }
        key = timestamped_key("fraud_runs/summary")
        upload_json(summary, key)
        print(f"\nRun summary stored to S3 at key: {key}")


if __name__ == "__main__":
    main()
