"""
generate_synthetic_customers.py

Generates N test customer records for exercising run_real_prediction()
across a variety of risk profiles - something the single fixed baseline
in feature_mapper.build_demo_feature_vector() can't do.

Two modes:

  --mode sample (default, RECOMMENDED)
      Bootstrap-samples real rows from your own processed test.csv,
      keeping only the 10 feature columns (never the target label).
      This preserves the real relationships between features (e.g. high
      DebtRatio tending to co-occur with more late-payment history)
      because each row is an actual historical record, not independently
      generated numbers. Tagged "source": "sampled_from_test_set".

  --mode distribution
      Fits an independent normal distribution (mean/std, clipped to the
      observed min/max) to EACH feature separately and draws new values
      from it. WARNING: this does NOT preserve correlations between
      features - a row from this mode might combine "very high income"
      with "very high number of 90-day-late payments" in a way that
      never actually occurs together in real data, since each feature is
      sampled independently. Use this only when you specifically want
      stress-test values that go beyond what's in your training data;
      prefer --mode sample otherwise. Tagged "source": "synthetic_distribution".

Every generated record is tagged with its `source` and `is_synthetic:
true` so downstream consumers (the dashboard, prediction storage) can
never confuse these with real individual customers.

Usage:
    python generate_synthetic_customers.py --bucket ai-financial-risk-platform-<ACCOUNT_ID> \
        --count 20 --mode sample --output synthetic_customers.json
"""

import argparse
import json
from datetime import datetime, timezone

import numpy as np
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

# Columns that are inherently non-negative integer counts - clip/round
# accordingly regardless of which mode generated them.
COUNT_COLUMNS = [
    "NumberOfTime30-59DaysPastDueNotWorse", "age",
    "NumberOfOpenCreditLinesAndLoans", "NumberOfTimes90DaysLate",
    "NumberRealEstateLoansOrLines", "NumberOfTime60-89DaysPastDueNotWorse",
    "NumberOfDependents",
]


def sample_from_real_data(df: pd.DataFrame, count: int, seed: int = None) -> pd.DataFrame:
    """Bootstrap-samples real rows (features only) - preserves real feature correlations."""
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(df), size=count)
    return df[FEATURE_COLUMNS].iloc[indices].reset_index(drop=True)


def sample_from_distribution(df: pd.DataFrame, count: int, seed: int = None) -> pd.DataFrame:
    """
    Independently samples each feature from a normal distribution fit to
    its observed mean/std, clipped to the observed min/max. Does NOT
    preserve cross-feature correlations - see module docstring warning.
    """
    rng = np.random.default_rng(seed)
    result = {}
    for col in FEATURE_COLUMNS:
        mean, std = df[col].mean(), df[col].std()
        lo, hi = df[col].min(), df[col].max()
        values = rng.normal(loc=mean, scale=std, size=count)
        values = np.clip(values, lo, hi)
        if col in COUNT_COLUMNS:
            values = np.round(values).astype(int)
        result[col] = values
    return pd.DataFrame(result)[FEATURE_COLUMNS]


def build_records(df: pd.DataFrame, source_tag: str) -> list:
    records = []
    for _, row in df.iterrows():
        record = row.to_dict()
        record["is_synthetic"] = True
        record["source"] = source_tag
        record["generated_at"] = datetime.now(timezone.utc).isoformat()
        records.append(record)
    return records


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--test-key", default="data/processed/test.csv")
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--mode", choices=["sample", "distribution"], default="sample")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", default="synthetic_customers.json")
    args = parser.parse_args()

    source_uri = f"s3://{args.bucket}/{args.test_key}"
    print(f"Reading {source_uri} ...")
    df = pd.read_csv(source_uri)

    missing = [c for c in FEATURE_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Source data is missing expected columns: {missing}")

    if args.mode == "sample":
        generated = sample_from_real_data(df, args.count, args.seed)
        source_tag = "sampled_from_test_set"
    else:
        generated = sample_from_distribution(df, args.count, args.seed)
        source_tag = "synthetic_distribution"
        print(
            "WARNING: --mode distribution does not preserve correlations "
            "between features. Some generated rows may combine values "
            "that would never co-occur in real data."
        )

    records = build_records(generated, source_tag)

    with open(args.output, "w") as f:
        json.dump(records, f, indent=2, default=str)

    print(f"Generated {len(records)} test customer records -> {args.output}")
    print(f"Mode: {args.mode} (source tag: {source_tag})")
    print("Preview of first record:")
    print(json.dumps(records[0], indent=2, default=str))


if __name__ == "__main__":
    main()
