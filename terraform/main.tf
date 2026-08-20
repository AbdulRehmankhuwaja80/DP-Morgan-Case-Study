terraform {
  required_version = ">= 1.5"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.4"
    }
  }

  # Optional: uncomment and configure a remote backend (e.g. S3 + DynamoDB
  # lock table) once you're ready to share state across machines. Left as
  # local state for now since this is a single-developer learning project.
  #
  # backend "s3" {
  #   bucket = "ai-financial-risk-platform-632630731119-tfstate"
  #   key    = "terraform.tfstate"
  #   region = "us-east-1"
  # }
}

provider "aws" {
  region = var.aws_region
}
