"""
train_from_rds.py

Same RandomForestClassifier training logic as ml/src/train.py, but reads
the training data from the RDS warehouse (credit_train table) instead of
an S3 CSV - this is the "Data Warehouse -> Machine Learning" leg of the
architecture. Run spark/transform_to_rds.py first to populate the table.

Usage:
    python ml/src/train_from_rds.py
"""

import sys
from pathlib import Path

import joblib
import pandas as pd
import psycopg2
import sklearn
from sklearn.ensemble import RandomForestClassifier

# Allow running this script directly without -m or a pre-configured
# PYTHONPATH - see spark/transform_market_data_to_rds.py for why this is needed.
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from ingestion.config import RDS_DB_NAME, RDS_HOST, RDS_PASSWORD, RDS_PORT, RDS_USERNAME

REQUIRED_SKLEARN_PREFIX = "1.2"

FEATURE_COLUMNS = [
    "RevolvingUtilizationOfUnsecuredLines", "age",
    "NumberOfTime30-59DaysPastDueNotWorse", "DebtRatio", "MonthlyIncome",
    "NumberOfOpenCreditLinesAndLoans", "NumberOfTimes90DaysLate",
    "NumberRealEstateLoansOrLines", "NumberOfTime60-89DaysPastDueNotWorse",
    "NumberOfDependents",
]
TARGET_COLUMN = "SeriousDlqin2yrs"


def assert_sklearn_version():
    if not sklearn.__version__.startswith(REQUIRED_SKLEARN_PREFIX):
        raise RuntimeError(
            f"scikit-learn {sklearn.__version__} is active, but this "
            f"project requires {REQUIRED_SKLEARN_PREFIX}.x to match the "
            f"SageMaker serving container. See docs/known_issues.md."
        )


def load_from_rds(table: str = "credit_train") -> pd.DataFrame:
    missing = [name for name, val in [
        ("RDS_HOST", RDS_HOST), ("RDS_DB_NAME", RDS_DB_NAME),
        ("RDS_USERNAME", RDS_USERNAME), ("RDS_PASSWORD", RDS_PASSWORD),
    ] if not val]
    if missing:
        raise EnvironmentError(
            f"Missing required RDS environment variables: {missing}. "
            f"Set them in .env - see docs/rds_warehouse.md."
        )

    conn = psycopg2.connect(
        host=RDS_HOST, port=RDS_PORT, dbname=RDS_DB_NAME,
        user=RDS_USERNAME, password=RDS_PASSWORD,
    )
    try:
        df = pd.read_sql(f"SELECT * FROM {table}", conn)
    finally:
        conn.close()
    return df


def main():
    assert_sklearn_version()
    print(f"scikit-learn version confirmed: {sklearn.__version__}")

    print("Loading training data from RDS warehouse (credit_train)...")
    train = load_from_rds("credit_train")
    print(f"Loaded {len(train)} rows from RDS")

    X_train = train[FEATURE_COLUMNS]
    y_train = train[TARGET_COLUMN]

    print("Training RandomForestClassifier...")
    model = RandomForestClassifier(
        n_estimators=200, max_depth=12, min_samples_leaf=5,
        class_weight="balanced", random_state=42, n_jobs=-1,
    )
    model.fit(X_train, y_train)

    output_path = "random_forest_risk_model_from_rds.joblib"
    joblib.dump(model, output_path)
    print(f"Saved model to {output_path}")
    print(
        "Next: run ml/src/package_model.py to package this into a "
        "deployment archive if you want to deploy it as a new endpoint "
        "version, or ml/src/evaluate.py to check its metrics against "
        "the credit_test table."
    )


if __name__ == "__main__":
    main()
