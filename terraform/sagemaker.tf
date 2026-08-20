/*
  sagemaker.tf

  IMPORTANT - READ BEFORE UNCOMMENTING ANYTHING BELOW:

  The model, endpoint config, and endpoint currently in production
  (afr-random-forest-model-v4 / afr-risk-endpoint-config-v4b /
  afr-risk-endpoint-v4) were created directly via boto3 during iterative
  debugging - NOT through Terraform. This was intentional: the project
  went through four deployment attempts before one succeeded, and
  Terraform's plan/apply cycle is a poor fit for that kind of fast,
  log-driven iteration (see docs/known_issues.md for the full incident
  history).

  Running `terraform apply` with the resource blocks below UNCOMMENTED,
  without first importing the existing resources into state, WILL fail
  with a "resource already exists" error - exactly the same class of
  error we hit manually when a stale endpoint config already existed
  (ValidationException: Cannot create already existing ...).

  To bring the existing resources under Terraform management safely:

    1. Uncomment the resource blocks below.
    2. Run:
         terraform import aws_sagemaker_model.afr_model afr-random-forest-model-v4
         terraform import aws_sagemaker_endpoint_configuration.afr_endpoint_config afr-risk-endpoint-config-v4b
         terraform import aws_sagemaker_endpoint.afr_endpoint afr-risk-endpoint-v4
    3. Run `terraform plan` and read the diff CAREFULLY before applying -
       it should show near-zero changes if the resource blocks below
       match reality. If it proposes replacing/recreating anything,
       STOP and reconcile the config first (per spec section 23: never
       run terraform destroy or apply a plan that recreates a live,
       working endpoint without understanding exactly why).

  Until you do that import, leave these commented - Terraform will simply
  not know about the live endpoint, which is safe (no risk of conflict or
  accidental deletion).
*/

# resource "aws_sagemaker_model" "afr_model" {
#   name               = "afr-random-forest-model-v4"
#   execution_role_arn = data.aws_iam_role.sagemaker_execution_role.arn
#
#   primary_container {
#     image          = "683313688378.dkr.ecr.us-east-1.amazonaws.com/sagemaker-scikit-learn:1.2-1-cpu-py3"
#     model_data_url = "s3://${var.s3_bucket_name}/models/deployment_model_v4.tar.gz"
#
#     environment = {
#       SAGEMAKER_PROGRAM             = "inference.py"
#       SAGEMAKER_SUBMIT_DIRECTORY    = "s3://${var.s3_bucket_name}/models/deployment_model_v4.tar.gz"
#       SAGEMAKER_CONTAINER_LOG_LEVEL = "20"
#       SAGEMAKER_REGION              = var.aws_region
#     }
#   }
# }
#
# resource "aws_sagemaker_endpoint_configuration" "afr_endpoint_config" {
#   name = "afr-risk-endpoint-config-v4b"
#
#   production_variants {
#     variant_name           = "AllTraffic"
#     model_name             = aws_sagemaker_model.afr_model.name
#     initial_instance_count = 1
#     instance_type          = "ml.t2.medium"  # see docs/known_issues.md re: ml.m5.large quota
#     initial_variant_weight = 1.0
#   }
# }
#
# resource "aws_sagemaker_endpoint" "afr_endpoint" {
#   name                 = "afr-risk-endpoint-v4"
#   endpoint_config_name = aws_sagemaker_endpoint_configuration.afr_endpoint_config.name
# }
