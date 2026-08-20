"""
feature_mapper.py

============================================================================
CRITICAL LIMITATION - READ BEFORE USING (see project spec, section 19)
============================================================================
The trained Random Forest model expects exactly 10 features derived from
the Kaggle "Give Me Some Credit" dataset - an INDIVIDUAL-LEVEL, HISTORICAL
CREDIT BUREAU dataset (revolving utilization, past delinquencies, income,
open credit lines, real estate loans, dependents, etc.).

External market/macro APIs (Yahoo Finance, FRED, exchange rates) describe
a COMPLETELY DIFFERENT domain: stock prices, macroeconomic indicators, and
currency movements. There is NO valid statistical or business mapping from
"S&P 500 closing price" or "10-year Treasury yield" to an individual's
"revolving credit utilization" or "monthly income."

This module deliberately does NOT fabricate that mapping. It exposes two
clearly separated paths:

1. map_customer_record_to_features()
   For REAL predictions. Requires an actual individual credit record with
   all 10 named fields (e.g. from a lending platform or credit bureau feed
   - NOT from market data). This is the only path that produces a
   meaningful risk assessment.

2. build_demo_feature_vector()
   For DEMONSTRATING PIPELINE CONNECTIVITY ONLY: ingestion -> validation ->
   S3 storage -> feature vector -> SageMaker endpoint -> stored result.
   It returns a feature vector built from the TRAINING SET'S OWN
   statistical baseline (median of each feature across the training data),
   NOT derived from market data in any way. Every prediction produced
   through this path is tagged is_demo=True in its result payload and
   must never be presented as a real risk assessment. The market context
   that triggered the demo run is stored alongside the result purely as a
   timestamp/provenance record, not as model input.
============================================================================
"""

import json
import os
from pathlib import Path

# Exact feature order the model was trained on - order matters for a
# headerless CSV payload sent to the SageMaker endpoint.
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

_BASELINE_PATH = Path(__file__).parent.parent / "ml" / "models" / "feature_baseline.json"


class FeatureMappingError(ValueError):
    """Raised when a customer record is missing required credit features."""


def map_customer_record_to_features(record: dict) -> list:
    """
    REAL prediction path.

    `record` must be an actual individual credit record containing all 10
    FEATURE_COLUMNS keys (e.g. sourced from a lending platform's own
    customer database - not from a market API). Raises FeatureMappingError
    loudly if any field is missing, rather than silently defaulting, since
    a silent default would be exactly the kind of fabrication section 19
    warns against.
    """
    missing = [col for col in FEATURE_COLUMNS if col not in record]
    if missing:
        raise FeatureMappingError(
            f"Cannot build a real prediction: record is missing required "
            f"credit fields {missing}. Market/API data cannot substitute "
            f"for these fields - see feature_mapper.py module docstring."
        )
    return [record[col] for col in FEATURE_COLUMNS]


def load_feature_baseline() -> dict:
    """
    Loads per-feature baseline statistics (median) computed from the
    ACTUAL training data by scripts/compute_feature_baseline.py. This file
    must be generated once against the real train.csv - it is not
    hardcoded/guessed here, since inventing plausible-looking numbers
    would be its own form of fabrication.
    """
    if not _BASELINE_PATH.exists():
        raise FileNotFoundError(
            f"Feature baseline not found at {_BASELINE_PATH}. "
            f"Run scripts/compute_feature_baseline.py against the real "
            f"train.csv first - see docs/feature_mapping_limitation.md."
        )
    with open(_BASELINE_PATH) as f:
        return json.load(f)


def build_demo_feature_vector(market_context: dict) -> dict:
    """
    DEMO / PLUMBING-TEST path only.

    Returns a feature vector equal to the training data's own statistical
    baseline (median per feature) - a "representative average customer" -
    completely independent of `market_context`. market_context is not used
    to derive any feature value; it is only carried through into the
    returned payload as provenance (what market snapshot triggered this
    demo run, and when), so downstream consumers can see exactly what did
    and didn't influence the prediction.

    Returns a dict with:
      - features: ordered list of 10 baseline values (FEATURE_COLUMNS order)
      - is_demo: always True
      - warning: human-readable disclaimer
      - market_context_snapshot: the input, stored for provenance only
    """
    baseline = load_feature_baseline()
    features = [baseline[col] for col in FEATURE_COLUMNS]

    print(
        "[feature_mapper] WARNING: building a DEMO feature vector from the "
        "training baseline, NOT from market data. This tests pipeline "
        "connectivity only and is not a real risk assessment."
    )

    return {
        "features": features,
        "is_demo": True,
        "warning": (
            "This feature vector is the training data's baseline profile, "
            "not derived from the market data below. It demonstrates "
            "pipeline connectivity only - it is not a real credit risk "
            "assessment for any actual person or entity."
        ),
        "market_context_snapshot": market_context,
    }


def features_to_csv_payload(features: list) -> str:
    """Format a feature list as the headerless CSV string inference.py expects."""
    return ",".join(str(v) for v in features)
