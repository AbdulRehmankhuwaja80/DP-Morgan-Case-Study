"""
verify_endpoint.py

Standalone, dependency-light health check for the SageMaker endpoint.
Run this any time you want a definitive PASS/FAIL answer to "is the
credit-risk model actually working right now" - independent of the
ingestion pipeline, the fraud module, Kafka, or anything else in this
project.

Checks, in order:
  1. The endpoint exists and its status is InService
  2. A real prediction request succeeds and returns the expected shape
  3. The returned risk_probability is a sane number between 0 and 1

Usage:
    python ml/src/verify_endpoint.py --endpoint afr-risk-endpoint-v4
"""

import argparse
import json
import sys

import boto3


def check_endpoint_status(sm_client, endpoint_name: str) -> bool:
    print(f"[1/3] Checking endpoint status for '{endpoint_name}'...")
    try:
        desc = sm_client.describe_endpoint(EndpointName=endpoint_name)
    except Exception as e:
        print(f"  FAIL: could not describe endpoint - {e}")
        return False

    status = desc["EndpointStatus"]
    print(f"  Status: {status}")
    if status != "InService":
        print(f"  FAIL: expected InService, got {status}")
        if "FailureReason" in desc:
            print(f"  FailureReason: {desc['FailureReason']}")
        return False

    print("  PASS: endpoint is InService")
    return True


def check_real_prediction(runtime_client, endpoint_name: str) -> bool:
    print("[2/3] Sending a real test prediction...")
    # A known real row's worth of features (low-risk profile shape)
    test_payload = "0.019252081,66.0,0.0,0.433925811,5175.0,13.0,0.0,1.0,0.0,0.0"

    try:
        response = runtime_client.invoke_endpoint(
            EndpointName=endpoint_name,
            ContentType="text/csv",
            Body=test_payload,
        )
        result = json.loads(response["Body"].read().decode())
    except Exception as e:
        print(f"  FAIL: invoke_endpoint raised an error - {e}")
        return False

    print(f"  Response: {result}")

    if "predictions" not in result or "risk_probabilities" not in result:
        print("  FAIL: response missing expected keys (predictions, risk_probabilities)")
        return False

    print("  PASS: response has the expected shape")
    return True, result


def check_probability_sane(result: dict) -> bool:
    print("[3/3] Checking the risk probability is a sane value...")
    try:
        prob = result["risk_probabilities"][0]
    except (KeyError, IndexError):
        print("  FAIL: could not extract risk_probabilities[0]")
        return False

    print(f"  risk_probability = {prob}")
    if not (0.0 <= prob <= 1.0):
        print(f"  FAIL: {prob} is not a valid probability (must be between 0 and 1)")
        return False

    print("  PASS: probability is in a valid range")
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--endpoint", default="afr-risk-endpoint-v4")
    parser.add_argument("--region", default="us-east-1")
    args = parser.parse_args()

    sm = boto3.client("sagemaker", region_name=args.region)
    runtime = boto3.client("sagemaker-runtime", region_name=args.region)

    results = []
    results.append(check_endpoint_status(sm, args.endpoint))

    pred_result = check_real_prediction(runtime, args.endpoint)
    if isinstance(pred_result, tuple):
        pred_ok, result = pred_result
        results.append(pred_ok)
        results.append(check_probability_sane(result) if pred_ok else False)
    else:
        results.append(pred_result)
        results.append(False)

    print()
    if all(results):
        print("=" * 50)
        print("ALL CHECKS PASSED - SageMaker endpoint is healthy.")
        print("=" * 50)
        sys.exit(0)
    else:
        print("=" * 50)
        print("ONE OR MORE CHECKS FAILED - see output above.")
        print("=" * 50)
        sys.exit(1)


if __name__ == "__main__":
    main()
