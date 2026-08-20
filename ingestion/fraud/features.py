"""
features.py

Converts a batch of raw transaction records into the numeric feature
matrix fraud_scorer.py actually looks at. Every feature here is something
a real fraud system could compute from transaction metadata alone - no
ground-truth labels are used as input (those are stripped out here and
only reattached afterward for evaluation).

Features:
  amount                    - transaction amount
  amount_to_account_avg     - amount / that account's average amount
                               across the WHOLE batch (a simplification;
                               a production system would use only prior
                               history to avoid any lookahead)
  hour_of_day                - 0-23
  is_night                   - 1 if hour is between 1am-5am
  is_weekend                 - 1 if Saturday/Sunday
  is_new_merchant             - 1/0, taken directly from the transaction
  is_high_risk_category        - 1 if merchant_category is in a higher-risk set
  tx_count_last_hour          - how many other transactions this account made
                               in the hour before this one (velocity signal)
  minutes_since_last_tx       - gap since this account's previous transaction
                               (large value if it's the account's first)
  country_changed_from_last   - 1 if this transaction's country differs from
                               the account's immediately preceding transaction
"""

import pandas as pd

HIGH_RISK_CATEGORIES = {"electronics", "jewelry", "cash_advance"}

FEATURE_COLUMNS = [
    "amount",
    "amount_to_account_avg",
    "hour_of_day",
    "is_night",
    "is_weekend",
    "is_new_merchant",
    "is_high_risk_category",
    "tx_count_last_hour",
    "minutes_since_last_tx",
    "country_changed_from_last",
]


def engineer_features(transactions: list) -> pd.DataFrame:
    df = pd.DataFrame(transactions)
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df = df.sort_values(["account_id", "timestamp"]).reset_index(drop=True)

    # Per-account average amount across the batch (simplified - see docstring)
    acct_avg = df.groupby("account_id")["amount"].transform("mean")
    df["amount_to_account_avg"] = df["amount"] / acct_avg.replace(0, 1)

    df["hour_of_day"] = df["timestamp"].dt.hour
    df["is_night"] = df["hour_of_day"].between(1, 5).astype(int)
    df["is_weekend"] = df["timestamp"].dt.dayofweek.isin([5, 6]).astype(int)
    df["is_new_merchant"] = df["is_new_merchant"].astype(int)
    df["is_high_risk_category"] = df["merchant_category"].isin(HIGH_RISK_CATEGORIES).astype(int)

    # Velocity: count of this account's transactions in the hour preceding each row.
    #
    # NOTE: pandas 3.x's groupby(...).apply() excludes the grouping column
    # from the group passed into the function AND from the result, even
    # with group_keys=False (verified empirically - this is a real pandas
    # behavior change, not a guess). We work around it by not depending on
    # account_id inside the function, then rejoining engineered columns
    # back onto the original df via the preserved row index afterward.
    def velocity_and_gap(group: pd.DataFrame) -> pd.DataFrame:
        times = group["timestamp"].values
        countries = group["country"].values
        counts = []
        gaps = []
        country_changed = []
        prev_country = None
        for i, t in enumerate(times):
            window_start = t - pd.Timedelta(hours=1)
            count = ((times[:i] >= window_start) & (times[:i] < t)).sum()
            counts.append(int(count))
            if i == 0:
                gaps.append(24 * 60.0)  # no prior tx - treat as "long ago"
            else:
                gap_minutes = (t - times[i - 1]) / pd.Timedelta(minutes=1)
                gaps.append(float(gap_minutes))
            current_country = countries[i]
            country_changed.append(int(prev_country is not None and current_country != prev_country))
            prev_country = current_country
        return pd.DataFrame({
            "tx_count_last_hour": counts,
            "minutes_since_last_tx": gaps,
            "country_changed_from_last": country_changed,
        }, index=group.index)

    engineered = df.groupby("account_id", group_keys=False)[
        ["timestamp", "country"]
    ].apply(velocity_and_gap)

    df = df.join(engineered)
    return df


def feature_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """Returns ONLY the numeric feature columns, in fixed order, for the model."""
    return df[FEATURE_COLUMNS]
