/*
  iam.tf

  The SageMaker execution role already exists (spec section 14) and is
  referenced here as a data source. It currently has two AWS-managed
  broad policies attached:
    - AmazonSageMakerFullAccess
    - AmazonS3FullAccess

  Per spec section 14: "For a production implementation, recommend
  replacing broad permissions with least-privilege policies." The
  commented resource block below shows what a scoped-down policy would
  look like - restricted to only this project's bucket and only the
  SageMaker actions actually used (create/describe/invoke model,
  endpoint-config, endpoint). It is left commented rather than applied
  automatically, since tightening permissions on a role already in active
  use could break the live endpoint if any required action was missed -
  this should be tested in a non-critical window, not applied blindly.
*/

data "aws_iam_role" "sagemaker_execution_role" {
  name = var.sagemaker_execution_role_name
}

# --- Least-privilege alternative (NOT applied by default) -----------------
#
# resource "aws_iam_policy" "afr_least_privilege" {
#   name        = "AFR-SageMaker-LeastPrivilege"
#   description = "Scoped-down policy for the AI Financial Risk Platform project bucket + SageMaker actions"
#
#   policy = jsonencode({
#     Version = "2012-10-17"
#     Statement = [
#       {
#         Sid    = "S3ProjectBucketOnly"
#         Effect = "Allow"
#         Action = ["s3:GetObject", "s3:PutObject", "s3:ListBucket"]
#         Resource = [
#           "arn:aws:s3:::${var.s3_bucket_name}",
#           "arn:aws:s3:::${var.s3_bucket_name}/*"
#         ]
#       },
#       {
#         Sid    = "SageMakerModelAndEndpointActions"
#         Effect = "Allow"
#         Action = [
#           "sagemaker:CreateModel", "sagemaker:DescribeModel", "sagemaker:DeleteModel",
#           "sagemaker:CreateEndpointConfig", "sagemaker:DescribeEndpointConfig", "sagemaker:DeleteEndpointConfig",
#           "sagemaker:CreateEndpoint", "sagemaker:DescribeEndpoint", "sagemaker:DeleteEndpoint",
#           "sagemaker:InvokeEndpoint"
#         ]
#         Resource = "*"
#       },
#       {
#         Sid    = "CloudWatchLogs"
#         Effect = "Allow"
#         Action = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents", "logs:DescribeLogStreams"]
#         Resource = "arn:aws:logs:*:*:log-group:/aws/sagemaker/*"
#       }
#     ]
#   })
# }
#
# To attach it (after reviewing carefully and testing against a non-live
# endpoint first):
#   resource "aws_iam_role_policy_attachment" "afr_least_privilege_attach" {
#     role       = data.aws_iam_role.sagemaker_execution_role.name
#     policy_arn = aws_iam_policy.afr_least_privilege.arn
#   }
