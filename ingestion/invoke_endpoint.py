"""
invoke_endpoint.py

Thin wrapper around sagemaker-runtime invoke_endpoint, shared by both the
ingestion pipeline and the dashboard's manual test panel.
"""

import json

import boto3

from ingestion.config import AWS_REGION, SAGEMAKER_ENDPOINT_NAME
from ingestion.feature_mapper import features_to_csv_payload

_runtime = boto3.client("sagemaker-runtime", region_name=AWS_REGION)


def invoke(features: list, endpoint_name: str = None) -> dict:
    """
    Sends a feature vector (in FEATURE_COLUMNS order) to the SageMaker
    endpoint and returns the parsed {"predictions": [...], "risk_probabilities": [...]}
    response. Raises the underlying boto3 exception on failure rather than
    swallowing it - callers decide how to handle/log errors.
    """
    endpoint_name = endpoint_name or SAGEMAKER_ENDPOINT_NAME
    payload = features_to_csv_payload(features)

    response = _runtime.invoke_endpoint(
        EndpointName=endpoint_name,
        ContentType="text/csv",
        Body=payload,
    )
    result = json.loads(response["Body"].read().decode())
    return result
