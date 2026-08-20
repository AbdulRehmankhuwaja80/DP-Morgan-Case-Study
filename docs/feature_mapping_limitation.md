# Feature Mapping Limitation (Spec Section 19)

## The core constraint

The trained model expects exactly these 10 features, in this order,
sourced from the Kaggle "Give Me Some Credit" dataset:

1. RevolvingUtilizationOfUnsecuredLines
2. age
3. NumberOfTime30-59DaysPastDueNotWorse
4. DebtRatio
5. MonthlyIncome
6. NumberOfOpenCreditLinesAndLoans
7. NumberOfTimes90DaysLate
8. NumberRealEstateLoansOrLines
9. NumberOfTime60-89DaysPastDueNotWorse
10. NumberOfDependents

These are all **individual-level, historical credit-bureau facts** about
a specific person's borrowing behavior.

The external APIs integrated in `ingestion/` (Yahoo Finance, FRED,
exchange rates) describe an entirely different domain: **aggregate market
and macroeconomic conditions** - stock index levels, federal funds rate,
currency exchange rates. None of these describe any individual's
borrowing history, income, or credit utilization.

**There is no valid statistical or business transformation from "S&P 500
closed at 5,200" to "this specific person's debt ratio is 0.43."**
Inventing one - e.g. arbitrarily deriving a fake "debt ratio" from a
stock index level - would produce numbers that look like real input but
carry no genuine predictive signal, which is explicitly what spec section
19 warns against: *"Do not fabricate customer credit features from
unrelated market data."*

## How this project handles it

`ingestion/feature_mapper.py` exposes two clearly separated paths:

### 1. Real predictions - `map_customer_record_to_features()`
Requires an actual dict with all 10 named credit fields. This would come
from a real lending platform's customer database or credit bureau feed -
never from a market API. Raises an error loudly if any field is missing,
rather than silently defaulting to a guessed value.

### 2. Demo / pipeline-connectivity test - `build_demo_feature_vector()`
Used by `ingestion/run_pipeline.py` to demonstrate the full ingestion →
S3 → feature vector → SageMaker endpoint → stored result flow without
access to real customer data. It returns the **training data's own
statistical baseline** (median of each feature, computed by
`ml/src/compute_feature_baseline.py` from the real `train.csv` -
never hand-typed or guessed) - essentially "a representative average
training-set customer." The market data fetched in the same pipeline run
is attached to the result purely as a timestamp/provenance record, **not**
as model input.

Every result produced this way is tagged `"is_demo": true` with an
explicit warning string, both in the S3-stored JSON and in the dashboard,
so it can never be mistaken for a real risk assessment.

## What a "real" implementation would need

To move beyond the demo path, this project would need an actual source of
individual credit records - e.g. a partnership with a lending platform,
a credit bureau data feed, or (for a fully synthetic portfolio demo)
generated synthetic *individual* records that are explicitly labeled as
synthetic test data, as opposed to deriving pseudo-features from
unrelated market aggregates.
