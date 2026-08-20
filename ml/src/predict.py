"""
predict.py

Local prediction helper for testing the trained model directly (offline,
no SageMaker endpoint involved) - useful for quick sanity checks before
packaging and deploying.

Usage:
    python predict.py --model-path random_forest_risk_model.joblib \
        --features 0.0192,66,0,0.4339,5175,13,0,1,0,0
"""

import argparse

import joblib
import numpy as np

FEATURE_COLUMNS = [
    "RevolvingUtilizationOfUnsecuredLines", "age",
    "NumberOfTime30-59DaysPastDueNotWorse", "DebtRatio", "MonthlyIncome",
    "NumberOfOpenCreditLinesAndLoans", "NumberOfTimes90DaysLate",
    "NumberRealEstateLoansOrLines", "NumberOfTime60-89DaysPastDueNotWorse",
    "NumberOfDependents"
]


def predict_local(model_path: str, features: list) -> dict:
    if len(features) != len(FEATURE_COLUMNS):
        raise ValueError(
            f"Expected {len(FEATURE_COLUMNS)} features, got {len(features)}"
        )

    model = joblib.load(model_path)
    X = np.array(features).reshape(1, -1)

    prediction = model.predict(X)
    probability = model.predict_proba(X)[:, 1]

    return {
        "predictions": prediction.tolist(),
        "risk_probabilities": probability.tolist(),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-path", default="random_forest_risk_model.joblib")
    parser.add_argument(
        "--features",
        required=True,
        help=f"Comma-separated values in order: {', '.join(FEATURE_COLUMNS)}",
    )
    args = parser.parse_args()

    features = [float(v) for v in args.features.split(",")]
    result = predict_local(args.model_path, features)
    print(result)


if __name__ == "__main__":
    main()
