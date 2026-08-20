"""
test_feature_mapper.py

Tests the two feature-mapping paths without needing live AWS access:
  - map_customer_record_to_features() fails loudly on missing fields
  - build_demo_feature_vector() works against a local baseline file and
    never derives values from market_context
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.append(str(Path(__file__).parent.parent))

from ingestion.feature_mapper import (
    FEATURE_COLUMNS,
    FeatureMappingError,
    build_demo_feature_vector,
    map_customer_record_to_features,
    features_to_csv_payload,
)


def test_map_customer_record_success():
    record = {col: 1.0 for col in FEATURE_COLUMNS}
    features = map_customer_record_to_features(record)
    assert features == [1.0] * len(FEATURE_COLUMNS)


def test_map_customer_record_missing_field_raises():
    record = {col: 1.0 for col in FEATURE_COLUMNS if col != "age"}
    with pytest.raises(FeatureMappingError):
        map_customer_record_to_features(record)


def test_build_demo_feature_vector_uses_baseline_not_market_data(tmp_path, monkeypatch):
    # Point the module at a temp baseline file with known values
    baseline = {col: float(i) for i, col in enumerate(FEATURE_COLUMNS)}
    baseline_path = tmp_path / "feature_baseline.json"
    with open(baseline_path, "w") as f:
        json.dump(baseline, f)

    import ingestion.feature_mapper as fm
    monkeypatch.setattr(fm, "_BASELINE_PATH", baseline_path)

    market_context = {"yahoo_finance": {"tickers": {"^GSPC": {"last_price": 9999}}}}
    result = fm.build_demo_feature_vector(market_context)

    # The returned features must equal the baseline exactly - proving
    # market_context values never leak into the feature vector.
    assert result["features"] == [baseline[col] for col in FEATURE_COLUMNS]
    assert result["is_demo"] is True
    assert result["market_context_snapshot"] == market_context


def test_features_to_csv_payload_format():
    payload = features_to_csv_payload([1, 2.5, 3])
    assert payload == "1,2.5,3"
