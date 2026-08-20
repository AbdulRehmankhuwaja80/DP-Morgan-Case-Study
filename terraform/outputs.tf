output "vpc_id" {
  value = data.aws_vpc.afr_vpc.id
}

output "subnet_ids" {
  value = [data.aws_subnet.afr_subnet_a.id, data.aws_subnet.afr_subnet_b.id]
}

output "security_group_id" {
  value = data.aws_security_group.afr_sagemaker_sg.id
}

output "s3_bucket_name" {
  value = data.aws_s3_bucket.afr_bucket.bucket
}

output "sagemaker_execution_role_arn" {
  value = data.aws_iam_role.sagemaker_execution_role.arn
}

output "sagemaker_endpoint_name" {
  value = var.sagemaker_endpoint_name
}

output "rds_endpoint" {
  value = aws_db_instance.afr_warehouse.address
}

output "rds_port" {
  value = aws_db_instance.afr_warehouse.port
}

output "rds_database_name" {
  value = aws_db_instance.afr_warehouse.db_name
}

output "sns_topic_arn" {
  value = aws_sns_topic.fraud_risk_alerts.arn
}

output "lambda_function_name" {
  value = aws_lambda_function.transaction_generator.function_name
}
