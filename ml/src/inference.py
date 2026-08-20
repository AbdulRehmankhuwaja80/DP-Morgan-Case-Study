"""
inference.py

SageMaker-compatible inference script (spec section 12). This is the
EXACT version that was verified working in production against
afr-risk-endpoint-v4 - passed the container health check and returned a
correct prediction on a real test row.

This file is deployed INSIDE deployment_model.tar.gz, at the archive
root alongside model.joblib. Do not nest it in a subfolder (spec section
11's "common deployment problem" #1 was caused by exactly that + a raw
.joblib upload instead of a tar.gz archive).
"""

import os
import json
import joblib
import pandas as pd

FEATURE_COLUMNS = [
    "RevolvingUtilizationOfUnsecuredLines", "age",
    "NumberOfTime30-59DaysPastDueNotWorse", "DebtRatio", "MonthlyIncome",
    "NumberOfOpenCreditLinesAndLoans", "NumberOfTimes90DaysLate",
    "NumberRealEstateLoansOrLines", "NumberOfTime60-89DaysPastDueNotWorse",
    "NumberOfDependents"
]


def model_fn(model_dir):
    model_path = os.path.join(model_dir, "model.joblib")
    model = joblib.load(model_path)
    print("Model loaded successfully!")
    return model


def input_fn(request_body, request_content_type):
    if request_content_type != "text/csv":
        raise ValueError(f"Unsupported content type: {request_content_type}")

    if isinstance(request_body, bytes):
        request_body = request_body.decode("utf-8")

    from io import StringIO
    df = pd.read_csv(StringIO(request_body), header=None)

    if df.shape[1] != len(FEATURE_COLUMNS):
        raise ValueError(
            f"Expected {len(FEATURE_COLUMNS)} columns, got {df.shape[1]}"
        )

    df.columns = FEATURE_COLUMNS
    return df


def predict_fn(input_data, model):
    predictions = model.predict(input_data)
    probabilities = model.predict_proba(input_data)[:, 1]
    return {
        "predictions": predictions.tolist(),
        "risk_probabilities": probabilities.tolist()
    }


def output_fn(prediction, accept):
    accepted_types = ("application/json", "*/*", "")
    if accept not in accepted_types:
        raise ValueError(f"Unsupported accept type: {accept}")
    return json.dumps(prediction), "application/json"
