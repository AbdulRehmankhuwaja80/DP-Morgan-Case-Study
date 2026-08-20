"""
train.py

Trains the RandomForestClassifier with the exact configuration verified
in 03_model_training.ipynb (ROC-AUC ~0.864, class-1 recall ~0.69).

IMPORTANT: must run under scikit-learn 1.2.x to match the SageMaker
scikit-learn:1.2-1-cpu-py3 serving container. A version mismatch here
(e.g. training under 1.3+) caused a real production incident on this
project - see docs/known_issues.md. This script asserts the version at
runtime rather than assuming it.

Usage:
    python train.py --bucket ai-financial-risk-platform-<ACCOUNT_ID>
"""

import argparse

import joblib
import pandas as pd
import sklearn
from sklearn.ensemble import RandomForestClassifier

REQUIRED_SKLEARN_PREFIX = "1.2"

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


def assert_sklearn_version():
    if not sklearn.__version__.startswith(REQUIRED_SKLEARN_PREFIX):
        raise RuntimeError(
            f"scikit-learn {sklearn.__version__} is active, but this "
            f"project requires {REQUIRED_SKLEARN_PREFIX}.x to match the "
            f"SageMaker serving container (sagemaker-scikit-learn:1.2-1-cpu-py3). "
            f"Run: pip install \"scikit-learn==1.2.2\" --break-system-packages "
            f"and RESTART YOUR KERNEL before re-running this script. "
            f"See docs/known_issues.md for the full incident writeup."
        )


def train_model(X_train, y_train) -> RandomForestClassifier:
    model = RandomForestClassifier(
        n_estimators=200,
        max_depth=12,
        min_samples_leaf=5,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
    )
    model.fit(X_train, y_train)
    return model


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--train-key", default="data/processed/train.csv")
    parser.add_argument("--output", default="random_forest_risk_model.joblib")
    args = parser.parse_args()

    assert_sklearn_version()
    print(f"scikit-learn version confirmed: {sklearn.__version__}")

    train = pd.read_csv(f"s3://{args.bucket}/{args.train_key}")
    X_train = train[FEATURE_COLUMNS]
    y_train = train[TARGET_COLUMN]

    print("Training RandomForestClassifier...")
    model = train_model(X_train, y_train)

    joblib.dump(model, args.output)
    print(f"Saved model to {args.output}")
    print(
        "Next: run evaluate.py to check metrics, then package_model.py "
        "to build the deployment_model.tar.gz archive."
    )


if __name__ == "__main__":
    main()
