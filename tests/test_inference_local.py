"""
test_inference_local.py

Tests inference.py's input_fn/predict_fn/output_fn logic in isolation,
using a mock model, so the request-handling logic can be verified without
needing a real SageMaker container.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.append(str(Path(__file__).parent.parent / "ml" / "src"))

import inference


class MockModel:
    def predict(self, X):
        return np.zeros(len(X), dtype=int)

    def predict_proba(self, X):
        return np.column_stack([np.full(len(X), 0.9), np.full(len(X), 0.1)])


def test_input_fn_parses_csv():
    body = "0.1,40,0,0.3,5000,8,0,1,0,0"
    df = inference.input_fn(body, "text/csv")
    assert list(df.columns) == inference.FEATURE_COLUMNS
    assert df.shape == (1, 10)


def test_input_fn_rejects_wrong_content_type():
    with pytest.raises(ValueError):
        inference.input_fn("irrelevant", "application/json")


def test_input_fn_rejects_wrong_column_count():
    with pytest.raises(ValueError):
        inference.input_fn("0.1,40,0", "text/csv")


def test_input_fn_handles_bytes_body():
    body = b"0.1,40,0,0.3,5000,8,0,1,0,0"
    df = inference.input_fn(body, "text/csv")
    assert df.shape == (1, 10)


def test_predict_fn_returns_expected_shape():
    df = inference.input_fn("0.1,40,0,0.3,5000,8,0,1,0,0", "text/csv")
    result = inference.predict_fn(df, MockModel())
    assert "predictions" in result
    assert "risk_probabilities" in result
    assert result["predictions"] == [0]


def test_output_fn_returns_json():
    body, content_type = inference.output_fn({"predictions": [0]}, "application/json")
    assert content_type == "application/json"
    assert json.loads(body) == {"predictions": [0]}


def test_output_fn_accepts_wildcard():
    body, content_type = inference.output_fn({"predictions": [0]}, "*/*")
    assert content_type == "application/json"


def test_output_fn_rejects_unsupported_accept():
    with pytest.raises(ValueError):
        inference.output_fn({"predictions": [0]}, "application/xml")
