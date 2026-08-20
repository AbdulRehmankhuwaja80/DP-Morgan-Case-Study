"""
preprocessing.py

Formalizes the preprocessing steps from 02_data_preprocessing.ipynb into a
reusable script (spec section 9): missing/invalid value handling, feature
selection, target separation, and train/test split. Reads the raw Kaggle
CSV from S3 and writes processed train/test splits back to S3.

Usage:
    python preprocessing.py --bucket ai-financial-risk-platform-<ACCOUNT_ID>
"""

import argparse

import pandas as pd
from sklearn.model_selection import train_test_split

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


def load_raw(bucket: str, raw_key: str) -> pd.DataFrame:
    return pd.read_csv(f"s3://{bucket}/{raw_key}")


def clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    # Drop the unnamed index column Kaggle's export sometimes includes
    unnamed_cols = [c for c in df.columns if c.startswith("Unnamed")]
    df = df.drop(columns=unnamed_cols, errors="ignore")

    # MonthlyIncome: missing values are common in this dataset. Median
    # imputation avoids dropping ~20% of rows while not injecting an
    # arbitrary/fabricated value - median is a defensible, documented choice.
    df["MonthlyIncome"] = df["MonthlyIncome"].fillna(df["MonthlyIncome"].median())

    # NumberOfDependents: missing usually means zero dependents reported.
    df["NumberOfDependents"] = df["NumberOfDependents"].fillna(0)

    # age: the dataset has a handful of rows with age == 0, which is
    # invalid. Drop these rather than impute, since age is not something
    # that should be guessed for a credit risk feature.
    df = df[df["age"] > 0]

    # DebtRatio and RevolvingUtilizationOfUnsecuredLines: known to contain
    # extreme outlier values (sometimes in the thousands) that are almost
    # certainly data entry errors, not real observations. Clip at the
    # 99.5th percentile rather than deleting rows, to avoid losing
    # otherwise-valid records.
    for col in ["DebtRatio", "RevolvingUtilizationOfUnsecuredLines"]:
        cap = df[col].quantile(0.995)
        df[col] = df[col].clip(upper=cap)

    return df


def split(df: pd.DataFrame, test_size: float = 0.2, random_state: int = 42):
    X = df[FEATURE_COLUMNS]
    y = df[TARGET_COLUMN]
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=random_state, stratify=y
    )
    train = X_train.copy()
    train[TARGET_COLUMN] = y_train
    test = X_test.copy()
    test[TARGET_COLUMN] = y_test
    return train, test


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--raw-key", default="data/raw/GiveMeSomeCredit-training.csv")
    parser.add_argument("--train-key", default="data/processed/train.csv")
    parser.add_argument("--test-key", default="data/processed/test.csv")
    args = parser.parse_args()

    print(f"Loading raw data from s3://{args.bucket}/{args.raw_key} ...")
    raw = load_raw(args.bucket, args.raw_key)
    print(f"Raw shape: {raw.shape}")
    print(f"Class distribution:\n{raw[TARGET_COLUMN].value_counts(normalize=True)}")

    cleaned = clean(raw)
    print(f"Cleaned shape: {cleaned.shape}")

    train, test = split(cleaned)
    print(f"Train shape: {train.shape}, Test shape: {test.shape}")

    train_uri = f"s3://{args.bucket}/{args.train_key}"
    test_uri = f"s3://{args.bucket}/{args.test_key}"
    train.to_csv(train_uri, index=False)
    test.to_csv(test_uri, index=False)
    print(f"Wrote {train_uri} and {test_uri}")


if __name__ == "__main__":
    main()
