/*
  lambda.tf

  Cloud-side transaction generation. This Lambda is intentionally independent
  from local Kafka because AWS Lambda cannot publish to localhost:9092 on your
  laptop. It writes raw transaction JSON to S3, then local/batch scoring can
  read transactions/lambda/ and publish SNS alerts.
*/

data "archive_file" "transaction_lambda_zip" {
  type        = "zip"
  source_file = "${path.module}/../lambda_functions/generate_transaction_lambda.py"
  output_path = "${path.module}/function.zip"
}

resource "aws_iam_role" "lambda_transaction_generator" {
  name = "${var.lambda_function_name}-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
        Action = "sts:AssumeRole"
      }
    ]
  })

  tags = {
    Project = "ai-financial-risk-platform"
  }
}

resource "aws_iam_role_policy_attachment" "lambda_basic_execution" {
  role       = aws_iam_role.lambda_transaction_generator.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "lambda_s3_write" {
  name = "afr-lambda-s3-transaction-write"
  role = aws_iam_role.lambda_transaction_generator.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:PutObject"
        ]
        Resource = "arn:aws:s3:::${var.s3_bucket_name}/transactions/lambda/*"
      }
    ]
  })
}

resource "aws_cloudwatch_log_group" "lambda_transaction_generator" {
  name              = "/aws/lambda/${var.lambda_function_name}"
  retention_in_days = 14

  tags = {
    Project = "ai-financial-risk-platform"
  }
}

resource "aws_lambda_function" "transaction_generator" {
  function_name    = var.lambda_function_name
  runtime          = "python3.12"
  handler          = "generate_transaction_lambda.lambda_handler"
  role             = aws_iam_role.lambda_transaction_generator.arn
  filename         = data.archive_file.transaction_lambda_zip.output_path
  source_code_hash = data.archive_file.transaction_lambda_zip.output_base64sha256
  timeout          = 30

  environment {
    variables = {
      S3_BUCKET = var.s3_bucket_name
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.lambda_transaction_generator,
    aws_iam_role_policy_attachment.lambda_basic_execution,
    aws_iam_role_policy.lambda_s3_write,
  ]

  tags = {
    Project = "ai-financial-risk-platform"
  }
}

resource "aws_cloudwatch_event_rule" "transaction_schedule" {
  name                = "${var.lambda_function_name}-schedule"
  description         = "Generate synthetic AFR transactions on a schedule"
  schedule_expression = var.lambda_schedule_expression

  tags = {
    Project = "ai-financial-risk-platform"
  }
}

resource "aws_cloudwatch_event_target" "transaction_lambda" {
  rule      = aws_cloudwatch_event_rule.transaction_schedule.name
  target_id = "transaction-generator"
  arn       = aws_lambda_function.transaction_generator.arn
}

resource "aws_lambda_permission" "allow_eventbridge" {
  statement_id  = "AllowExecutionFromEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.transaction_generator.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.transaction_schedule.arn
}
