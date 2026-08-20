"""
test_fraud_pipeline.py

Tests the fraud generator, feature engineering, and scorer without any
AWS access - pure local logic verification.
"""

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

from ingestion.fraud.generate_transactions import generate_transactions
from ingestion.fraud.features import FEATURE_COLUMNS, engineer_features
from ingestion.fraud.scorer import evaluate_against_ground_truth, run_full_scoring


def test_generate_transactions_produces_suspicious_and_normal():
    transactions = generate_transactions(n_accounts=10, n_transactions=200, suspicious_rate=0.05, seed=1)
    n_suspicious = sum(1 for t in transactions if t["ground_truth_suspicious"])
    assert n_suspicious > 0
    assert n_suspicious < len(transactions)  # not everything is suspicious


def test_generate_transactions_no_target_leakage_needed():
    # Every transaction should have all required raw fields
    transactions = generate_transactions(n_accounts=5, n_transactions=50, seed=1)
    required = {"transaction_id", "account_id", "timestamp", "amount",
                "merchant_category", "merchant_name", "is_new_merchant", "country"}
    for t in transactions:
        assert required.issubset(t.keys())


def test_engineer_features_no_nans_and_account_id_preserved():
    transactions = generate_transactions(n_accounts=10, n_transactions=300, seed=2)
    df = engineer_features(transactions)
    assert "account_id" in df.columns
    assert not df[FEATURE_COLUMNS].isnull().any().any()


def test_engineer_features_velocity_detects_burst():
    # Build a hand-crafted burst: 5 transactions within 5 minutes on one account
    from datetime import datetime, timedelta, timezone
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    transactions = []
    for i in range(5):
        transactions.append({
            "transaction_id": f"tx-{i}",
            "account_id": "ACCT-TEST",
            "timestamp": (base + timedelta(minutes=i)).isoformat(),
            "amount": 50.0,
            "merchant_category": "groceries",
            "merchant_name": "store_1",
            "is_new_merchant": False,
            "country": "US",
            "ground_truth_suspicious": True,
            "ground_truth_pattern": "high_velocity",
        })
    df = engineer_features(transactions)
    # The last transaction in the burst should see high velocity count
    last_row = df.iloc[-1]
    assert last_row["tx_count_last_hour"] >= 4


def test_run_full_scoring_and_evaluate():
    transactions = generate_transactions(n_accounts=30, n_transactions=800, suspicious_rate=0.04, seed=3)
    model, scored = run_full_scoring(transactions, contamination=0.04)

    assert "anomaly_score" in scored.columns
    assert "is_flagged" in scored.columns
    assert scored["is_flagged"].sum() > 0

    result = evaluate_against_ground_truth(scored)
    assert 0.0 <= result["precision"] <= 1.0
    assert 0.0 <= result["recall"] <= 1.0
    # A working detector should do meaningfully better than zero recall
    assert result["recall"] > 0.1
