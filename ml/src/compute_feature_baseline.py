"""
compute_feature_baseline.py

Computes the per-feature median from the ACTUAL processed training data
and writes it to ml/models/feature_baseline.json. This file is what
ingestion/feature_mapper.py's build_demo_feature_vector() loads.

This must be run once (and re-run any time train.csv changes) against
real S3 data - the values are never hand-typed/guessed, since a guessed
"representative customer" would itself be a form of fabricated data.

Usage (run in SageMaker Studio or any environment with AWS credentials):
    python compute_feature_baseline.py \
        --bucket ai-financial-risk-platform-<ACCOUNT_ID> \
        --train-key data/processed/train.csv
"""

import argparse
import json
from pathlib import Path

import pandas as pd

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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bucket", required=True, help="S3 bucket name")
    parser.add_argument(
        "--train-key",
        default="data/processed/train.csv",
        help="S3 key for the processed training CSV",
    )
    parser.add_argument(
        "--output",
        default=str(Path(__file__).parent.parent / "models" / "feature_baseline.json"),
        help="Local output path for the baseline JSON",
    )
    args = parser.parse_args()

    s3_uri = f"s3://{args.bucket}/{args.train_key}"
    print(f"Reading {s3_uri} ...")
    train = pd.read_csv(s3_uri)

    missing = [c for c in FEATURE_COLUMNS if c not in train.columns]
    if missing:
        raise ValueError(f"train.csv is missing expected columns: {missing}")

    baseline = {col: float(train[col].median()) for col in FEATURE_COLUMNS}

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(baseline, f, indent=2)

    print(f"Wrote baseline to {out_path}:")
    print(json.dumps(baseline, indent=2))
    print(
        "\nNote: age and dependents/loan-count fields are floats here "
        "because they came through pandas median(); inference.py's model "
        "was trained tolerant of float inputs for these, consistent with "
        "how sklearn treats them internally, but review these values "
        "before treating them as final."
    )


if __name__ == "__main__":
    main()
