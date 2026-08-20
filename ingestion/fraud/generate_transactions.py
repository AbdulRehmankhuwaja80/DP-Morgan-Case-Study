"""
generate_transactions.py

Generates synthetic financial transactions across a set of accounts, with
realistic "normal" spending patterns plus deliberately INJECTED suspicious
patterns. The injected labels (`ground_truth_suspicious`,
`ground_truth_pattern`) exist ONLY so we can measure how well the
unsupervised fraud_scorer.py detects them - they are never fed to the
detector as input, since real fraud detection doesn't get to see the
answer key. Think of them as an answer key for grading a test, not as
part of the test itself.

Injected suspicious patterns:
  - large_amount_odd_hour:   a transaction far above the account's normal
                              amount, occurring between 1am-4am
  - high_velocity:           4+ transactions on the same account within
                              a 10-minute window
  - new_merchant_high_amount: a first-time merchant for that account,
                              paired with an unusually large amount, in a
                              higher-risk category (electronics, jewelry,
                              cash_advance)
  - impossible_travel:       two transactions on the same account in
                              different countries less than 2 hours apart

Usage:
    python generate_transactions.py --accounts 50 --transactions 2000 \
        --suspicious-rate 0.04 --output transactions.json
"""

import argparse
import json
import uuid
from datetime import datetime, timedelta, timezone

import numpy as np

MERCHANT_CATEGORIES = [
    "groceries", "dining", "utilities", "entertainment",
    "travel", "electronics", "jewelry", "cash_advance",
]
HIGH_RISK_CATEGORIES = {"electronics", "jewelry", "cash_advance"}
COUNTRIES = ["US", "GB", "DE", "PK", "SG", "AE"]


def _make_account_profiles(n_accounts: int, rng: np.random.Generator) -> dict:
    """Each account gets a stable 'typical' spending amount and home country."""
    profiles = {}
    for i in range(n_accounts):
        acct_id = f"ACCT-{i:04d}"
        profiles[acct_id] = {
            "typical_amount": float(rng.uniform(20, 300)),
            "home_country": rng.choice(COUNTRIES),
            "known_merchants": set(),
        }
    return profiles


def _normal_transaction(acct_id, profile, ts, rng) -> dict:
    amount = max(1.0, float(rng.normal(profile["typical_amount"], profile["typical_amount"] * 0.3)))
    category = rng.choice(MERCHANT_CATEGORIES)
    merchant = f"{category}_{rng.integers(1, 20)}"
    is_new_merchant = merchant not in profile["known_merchants"]
    profile["known_merchants"].add(merchant)

    return {
        "transaction_id": str(uuid.uuid4()),
        "account_id": acct_id,
        "timestamp": ts.isoformat(),
        "amount": round(amount, 2),
        "merchant_category": category,
        "merchant_name": merchant,
        "is_new_merchant": is_new_merchant,
        "country": profile["home_country"],
        "ground_truth_suspicious": False,
        "ground_truth_pattern": None,
    }


def _inject_pattern(pattern: str, acct_id, profile, ts, rng) -> list:
    """Returns a list of 1+ transactions embodying the given suspicious pattern."""
    if pattern == "large_amount_odd_hour":
        odd_hour_ts = ts.replace(hour=int(rng.integers(1, 5)), minute=int(rng.integers(0, 60)))
        tx = _normal_transaction(acct_id, profile, odd_hour_ts, rng)
        tx["amount"] = round(profile["typical_amount"] * rng.uniform(6, 12), 2)
        tx["ground_truth_suspicious"] = True
        tx["ground_truth_pattern"] = pattern
        return [tx]

    if pattern == "high_velocity":
        txs = []
        base = ts
        for i in range(rng.integers(4, 7)):
            t = base + timedelta(minutes=float(rng.uniform(0, 10)))
            tx = _normal_transaction(acct_id, profile, t, rng)
            tx["ground_truth_suspicious"] = True
            tx["ground_truth_pattern"] = pattern
            txs.append(tx)
        return txs

    if pattern == "new_merchant_high_amount":
        category = rng.choice(list(HIGH_RISK_CATEGORIES))
        merchant = f"{category}_new_{rng.integers(100, 999)}"
        tx = _normal_transaction(acct_id, profile, ts, rng)
        tx["merchant_category"] = category
        tx["merchant_name"] = merchant
        tx["is_new_merchant"] = True
        tx["amount"] = round(profile["typical_amount"] * rng.uniform(4, 8), 2)
        tx["ground_truth_suspicious"] = True
        tx["ground_truth_pattern"] = pattern
        return [tx]

    if pattern == "impossible_travel":
        tx1 = _normal_transaction(acct_id, profile, ts, rng)
        other_country = rng.choice([c for c in COUNTRIES if c != profile["home_country"]])
        t2 = ts + timedelta(minutes=float(rng.uniform(20, 110)))  # under 2 hours
        tx2 = _normal_transaction(acct_id, profile, t2, rng)
        tx2["country"] = other_country
        tx1["ground_truth_suspicious"] = True
        tx1["ground_truth_pattern"] = pattern
        tx2["ground_truth_suspicious"] = True
        tx2["ground_truth_pattern"] = pattern
        return [tx1, tx2]

    raise ValueError(f"Unknown pattern: {pattern}")


def generate_transactions(
    n_accounts: int = 50,
    n_transactions: int = 2000,
    suspicious_rate: float = 0.04,
    seed: int = 42,
) -> list:
    rng = np.random.default_rng(seed)
    profiles = _make_account_profiles(n_accounts, rng)
    account_ids = list(profiles.keys())

    start = datetime.now(timezone.utc) - timedelta(days=30)
    all_transactions = []
    patterns = ["large_amount_odd_hour", "high_velocity", "new_merchant_high_amount", "impossible_travel"]

    n_suspicious_events = int(n_transactions * suspicious_rate / 2)  # each event yields 1-6 txs
    n_normal = n_transactions

    for _ in range(n_normal):
        acct_id = rng.choice(account_ids)
        profile = profiles[acct_id]
        ts = start + timedelta(minutes=float(rng.uniform(0, 30 * 24 * 60)))
        all_transactions.append(_normal_transaction(acct_id, profile, ts, rng))

    for _ in range(n_suspicious_events):
        acct_id = rng.choice(account_ids)
        profile = profiles[acct_id]
        pattern = rng.choice(patterns)
        ts = start + timedelta(minutes=float(rng.uniform(0, 30 * 24 * 60)))
        all_transactions.extend(_inject_pattern(pattern, acct_id, profile, ts, rng))

    all_transactions.sort(key=lambda t: t["timestamp"])
    return all_transactions


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--accounts", type=int, default=50)
    parser.add_argument("--transactions", type=int, default=2000)
    parser.add_argument("--suspicious-rate", type=float, default=0.04)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", default="transactions.json")
    args = parser.parse_args()

    transactions = generate_transactions(
        args.accounts, args.transactions, args.suspicious_rate, args.seed
    )

    with open(args.output, "w") as f:
        json.dump(transactions, f, indent=2, default=str)

    n_suspicious = sum(1 for t in transactions if t["ground_truth_suspicious"])
    print(f"Generated {len(transactions)} transactions ({n_suspicious} tagged suspicious, "
          f"{n_suspicious/len(transactions):.1%}) -> {args.output}")


if __name__ == "__main__":
    main()
