variable "aws_region" {
  description = "AWS region for all resources"
  type        = string
  default     = "us-east-1"
}

variable "account_id" {
  description = "AWS account ID (used to build the S3 bucket name)"
  type        = string
  default     = "632630731119"
}

variable "vpc_id" {
  description = "ID of the existing AFR VPC - DO NOT change unless the VPC was recreated"
  type        = string
  default     = "vpc-03b3458b486ce902c"
}

variable "s3_bucket_name" {
  description = "Existing S3 bucket for the project"
  type        = string
  default     = "ai-financial-risk-platform-632630731119"
}

variable "sagemaker_execution_role_name" {
  description = "Existing IAM role name used by SageMaker"
  type        = string
  default     = "SageMakerExecutionRole-AIFinancialRisk"
}

variable "sagemaker_endpoint_name" {
  description = "Existing trained SageMaker endpoint used for risk prediction"
  type        = string
  default     = "afr-risk-endpoint-v4"
}

variable "rds_identifier" {
  description = "RDS PostgreSQL instance identifier for the AFR warehouse"
  type        = string
  default     = "afr-warehouse"
}

variable "rds_db_name" {
  description = "Initial PostgreSQL database name"
  type        = string
  default     = "afr_warehouse"
}

variable "rds_username" {
  description = "PostgreSQL master username"
  type        = string
  default     = "afradmin"
}

variable "rds_password" {
  description = "PostgreSQL master password. Set with TF_VAR_rds_password or terraform.tfvars; never commit it."
  type        = string
  sensitive   = true
}

variable "rds_instance_class" {
  description = "RDS instance class for the warehouse"
  type        = string
  default     = "db.t3.micro"
}

variable "rds_allocated_storage" {
  description = "Allocated storage for the RDS instance in GiB"
  type        = number
  default     = 20
}

variable "rds_engine_version" {
  description = "PostgreSQL engine version"
  type        = string
  default     = "16.4"
}

variable "rds_allowed_cidr_blocks" {
  description = "CIDR blocks allowed to connect to PostgreSQL, usually your public IP as x.x.x.x/32"
  type        = list(string)
}

variable "lambda_function_name" {
  description = "Name for the scheduled transaction generator Lambda"
  type        = string
  default     = "afr-generate-transaction"
}

variable "lambda_schedule_expression" {
  description = "EventBridge schedule for Lambda transaction generation"
  type        = string
  default     = "rate(3 minutes)"
}

variable "sns_topic_name" {
  description = "SNS topic name for fraud/risk alerts"
  type        = string
  default     = "afr-fraud-risk-alerts"
}

variable "sns_alert_email" {
  description = "Optional email endpoint to subscribe to the SNS alert topic. Leave blank to create only the topic."
  type        = string
  default     = ""
}
