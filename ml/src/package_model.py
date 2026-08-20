"""
package_model.py

Builds deployment_model.tar.gz with the EXACT structure SageMaker
requires (spec section 11): model.joblib and inference.py at the archive
ROOT, no nested subfolder. Verifies the archive contents after building,
since this exact mistake (nested folder, or a raw .joblib with no archive
at all) caused three failed deployments earlier in this project - see
docs/known_issues.md.

Usage:
    python package_model.py --bucket ai-financial-risk-platform-<ACCOUNT_ID> \
        --model-path random_forest_risk_model.joblib \
        --version v5
"""

import argparse
import shutil
import tarfile
from pathlib import Path

import boto3

THIS_DIR = Path(__file__).parent


def build_archive(model_path: str, output_path: str) -> None:
    inference_src = THIS_DIR / "inference.py"
    if not inference_src.exists():
        raise FileNotFoundError(f"inference.py not found at {inference_src}")

    staging_model = Path("model.joblib")
    shutil.copy(model_path, staging_model)

    with tarfile.open(output_path, "w:gz") as tar:
        tar.add(staging_model, arcname="model.joblib")
        tar.add(inference_src, arcname="inference.py")

    # Verify structure before anything gets uploaded - fail loudly here
    # rather than discover it via a failed SageMaker endpoint later.
    with tarfile.open(output_path, "r:gz") as tar:
        names = sorted(tar.getnames())
        expected = sorted(["model.joblib", "inference.py"])
        if names != expected:
            raise RuntimeError(
                f"Archive structure is wrong: got {names}, expected {expected}. "
                f"Refusing to upload a malformed archive."
            )
    print(f"Verified archive structure: {names}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--model-path", default="random_forest_risk_model.joblib")
    parser.add_argument("--version", required=True, help="e.g. v5")
    args = parser.parse_args()

    archive_name = f"deployment_model_{args.version}.tar.gz"
    build_archive(args.model_path, archive_name)

    s3 = boto3.client("s3")
    key = f"models/{archive_name}"
    s3.upload_file(archive_name, args.bucket, key)
    print(f"Uploaded s3://{args.bucket}/{key}")


if __name__ == "__main__":
    main()
