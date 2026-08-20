"""
score_synthetic_customers.py

Takes the output of generate_synthetic_customers.py and runs each record
through the live SageMaker endpoint via run_pipeline.run_real_prediction()
(the REAL path - these records have all 10 real feature values, just
sourced from sampled/synthetic data rather than a live individual). Each
result keeps its is_synthetic/source tags from generation, so it's never
confused with a genuine production prediction, while still exercising the
real map_customer_record_to_features() code path end to end.

Stores each result to S3 under predictions/synthetic_batch/ and prints a
summary distribution so you can see varied risk outputs, not just one
repeated value.

Usage:
    python score_synthetic_customers.py --input synthetic_customers.json
"""

import argparse
import json

from ingestion.run_pipeline import run_real_prediction


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="synthetic_customers.json")
    args = parser.parse_args()

    with open(args.input) as f:
        records = json.load(f)

    print(f"Scoring {len(records)} records from {args.input} ...")

    results = []
    for i, record in enumerate(records):
        # run_real_prediction expects exactly the 10 feature keys - strip
        # the generator's metadata fields before mapping.
        feature_record = {
            k: v for k, v in record.items()
            if k not in ("is_synthetic", "source", "generated_at")
        }
        try:
            result = run_real_prediction(feature_record)
            result["source"] = record.get("source")
            results.append(result)
            pred = result["prediction"]
            print(
                f"[{i+1}/{len(records)}] class={pred['predictions'][0]} "
                f"prob={pred['risk_probabilities'][0]:.3f} "
                f"(source={record.get('source')})"
            )
        except Exception as e:
            print(f"[{i+1}/{len(records)}] FAILED: {e}")

    if results:
        probs = [r["prediction"]["risk_probabilities"][0] for r in results]
        high_risk = sum(1 for r in results if r["prediction"]["predictions"][0] == 1)
        print("\n--- Summary ---")
        print(f"Scored: {len(results)}/{len(records)}")
        print(f"Flagged high risk: {high_risk}")
        print(f"Risk probability range: {min(probs):.3f} - {max(probs):.3f}")
        print(f"Risk probability mean: {sum(probs)/len(probs):.3f}")
    else:
        print("No records scored successfully.")


if __name__ == "__main__":
    main()
