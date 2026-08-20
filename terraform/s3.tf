/*
  s3.tf

  The project bucket already exists (spec section 4) - referenced here as
  a data source rather than a resource, so Terraform never attempts to
  create a duplicate or take destructive action on it.

  Structure inside the bucket (already in place):
    data/raw/          - original Kaggle CSV
    data/processed/    - train.csv, test.csv
    data/external/      - raw API snapshots (yahoo/, fred/, exchange_rate/)
    models/            - model.joblib, deployment_model_*.tar.gz, metrics.json
    predictions/        - stored prediction results (demo/ and real/)
*/

data "aws_s3_bucket" "afr_bucket" {
  bucket = var.s3_bucket_name
}
