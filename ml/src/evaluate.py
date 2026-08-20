"""
evaluate.py

Evaluates a trained model against the test set and reports all metrics
required by spec sections 6 and 10: accuracy, precision, recall, F1,
ROC-AUC, confusion matrix, and feature importance. Also writes a
metrics.json summary to S3 so the dashboard can display it without
needing to re-run evaluation.

Usage:
    python evaluate.py --bucket ai-financial-risk-platform-<ACCOUNT_ID> \
        --model-path random_forest_risk_model.joblib
"""

import argparse
import json
from datetime import datetime, timezone

import boto3
import joblib
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

FEATURE_COLUMNS = [
    "RevolvingUtilizationOfUnsecuredLines",
    "age",
    "NumberOfTime30-59DaysPastDueNotWorse",
    "DebtRatio",
    "MonthlyIncome",
    "NumberOfOpenCreditLinesAndLoans",
    "NumberOfTimes90DaysLate",
    "NumberRealEstateLoansOrLines",
    "NumberOfTime60-89DaysPastDueNotWorse",
    "NumberOfDependents",
]
TARGET_COLUMN = "SeriousDlqin2yrs"


def evaluate(model, X_test, y_test) -> dict:
    y_pred = model.predict(X_test)
    y_proba = model.predict_proba(X_test)[:, 1]

    metrics = {
        "accuracy": accuracy_score(y_test, y_pred),
        "precision": precision_score(y_test, y_pred),
        "recall": recall_score(y_test, y_pred),
        "f1_score": f1_score(y_test, y_pred),
        "roc_auc": roc_auc_score(y_test, y_proba),
        "confusion_matrix": confusion_matrix(y_test, y_pred).tolist(),
        "classification_report": classification_report(y_test, y_pred, output_dict=True),
        "feature_importance": dict(
            sorted(
                zip(FEATURE_COLUMNS, model.feature_importances_.tolist()),
                key=lambda kv: kv[1],
                reverse=True,
            )
        ),
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
    }
    return metrics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--test-key", default="data/processed/test.csv")
    parser.add_argument("--model-path", default="random_forest_risk_model.joblib")
    parser.add_argument(
        "--metrics-key",
        default="models/metrics.json",
        help="S3 key to store the metrics summary for the dashboard",
    )
    args = parser.parse_args()

    model = joblib.load(args.model_path)
    test = pd.read_csv(f"s3://{args.bucket}/{args.test_key}")
    X_test = test[FEATURE_COLUMNS]
    y_test = test[TARGET_COLUMN]

    metrics = evaluate(model, X_test, y_test)

    print(f"Accuracy:  {metrics['accuracy']:.4f}")
    print(f"Precision: {metrics['precision']:.4f}")
    print(f"Recall:    {metrics['recall']:.4f}  (reference point: ~0.69)")
    print(f"F1-score:  {metrics['f1_score']:.4f}")
    print(f"ROC-AUC:   {metrics['roc_auc']:.4f}  (reference point: ~0.864)")
    print(f"Confusion matrix: {metrics['confusion_matrix']}")
    print("Feature importance:")
    for feature, importance in metrics["feature_importance"].items():
        print(f"  {feature}: {importance:.4f}")

    s3 = boto3.client("s3")
    s3.put_object(
        Bucket=args.bucket,
        Key=args.metrics_key,
        Body=json.dumps(metrics, indent=2).encode("utf-8"),
        ContentType="application/json",
    )
    print(f"Wrote metrics summary to s3://{args.bucket}/{args.metrics_key}")


if __name__ == "__main__":
    main()
