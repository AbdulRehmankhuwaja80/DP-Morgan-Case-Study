/*
  networking.tf

  IMPORTANT: This file intentionally uses `data` sources, not `resource`
  blocks, for the VPC/subnets/IGW/route table/security group. All of these
  already exist in the account (verified live via the AWS CLI during
  Phase 1 inspection) and match spec section 15 exactly:

    VPC             10.0.0.0/16          vpc-03b3458b486ce902c
    Subnet 1        10.0.1.0/24 (1a)     subnet-0a6e9a4222e1be154
    Subnet 2        10.0.2.0/24 (1b)     subnet-01f486d278337f2f8
    Internet GW     afr-igw              igw-0f0f7b0f21e0b6f48
    Route table     afr-public-rt        rtb-0514eea0250906fa8
    Security group  afr-sagemaker-sg     sg-00c49776fb1b4c947

  Using `data` sources here means `terraform apply` can NEVER try to
  create, modify, or destroy this infrastructure - it only reads it, for
  reference in outputs.tf and for other resources (if any are added later)
  to depend on. This matches spec section 23's rule against automatically
  destroying or duplicating existing resources.

  Why VPC/subnets/IGW/route tables/security groups exist at all (for
  anyone reviewing this as documentation):
    - VPC: an isolated private network boundary for this project's
      resources, separate from the account's default VPC.
    - Subnets (two, in different AZs): required for high-availability
      SageMaker resources that need subnet placement; two AZs protect
      against a single-AZ outage.
    - Internet Gateway + route table: allow resources in the public
      subnets to reach the internet (needed for pulling container images,
      calling external APIs, etc.) via the 0.0.0.0/0 route.
    - Security group: controls what network traffic is allowed to/from
      SageMaker resources - currently permissive (0.0.0.0/0 egress) for
      simplicity on a learning project; tighten before any production use.
*/

data "aws_vpc" "afr_vpc" {
  id = var.vpc_id
}

data "aws_subnet" "afr_subnet_a" {
  filter {
    name   = "tag:Name"
    values = ["afr-public-subnet-1"]
  }
  vpc_id = var.vpc_id
}

data "aws_subnet" "afr_subnet_b" {
  filter {
    name   = "tag:Name"
    values = ["afr-public-subnet-2"]
  }
  vpc_id = var.vpc_id
}

data "aws_internet_gateway" "afr_igw" {
  filter {
    name   = "tag:Name"
    values = ["afr-igw"]
  }
}

data "aws_route_table" "afr_public_rt" {
  filter {
    name   = "tag:Name"
    values = ["afr-public-rt"]
  }
  vpc_id = var.vpc_id
}

data "aws_security_group" "afr_sagemaker_sg" {
  filter {
    name   = "group-name"
    values = ["afr-sagemaker-sg"]
  }
  vpc_id = var.vpc_id
}
