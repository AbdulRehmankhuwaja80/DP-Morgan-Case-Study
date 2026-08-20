/*
  rds.tf

  Amazon RDS replaces the Redshift box from the original diagram for this
  project. Local Spark writes cleaned tables here, and ml/src/train_from_rds.py
  can train from the credit_train table.
*/

resource "aws_security_group" "afr_rds_sg" {
  name        = "afr-rds-sg"
  description = "Allow local Spark/Postgres access to the AFR RDS warehouse"
  vpc_id      = data.aws_vpc.afr_vpc.id

  ingress {
    description = "PostgreSQL from approved client CIDRs"
    from_port   = 5432
    to_port     = 5432
    protocol    = "tcp"
    cidr_blocks = var.rds_allowed_cidr_blocks
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name    = "afr-rds-sg"
    Project = "ai-financial-risk-platform"
  }
}

resource "aws_db_subnet_group" "afr_rds" {
  name       = "afr-rds-subnet-group"
  subnet_ids = [data.aws_subnet.afr_subnet_a.id, data.aws_subnet.afr_subnet_b.id]

  tags = {
    Name    = "afr-rds-subnet-group"
    Project = "ai-financial-risk-platform"
  }
}

resource "aws_db_instance" "afr_warehouse" {
  identifier             = var.rds_identifier
  instance_class         = var.rds_instance_class
  allocated_storage      = var.rds_allocated_storage
  engine                 = "postgres"
  engine_version         = var.rds_engine_version
  db_name                = var.rds_db_name
  username               = var.rds_username
  password               = var.rds_password
  db_subnet_group_name   = aws_db_subnet_group.afr_rds.name
  vpc_security_group_ids = [aws_security_group.afr_rds_sg.id]

  publicly_accessible     = true
  backup_retention_period = 0
  skip_final_snapshot     = true
  deletion_protection     = false

  tags = {
    Name    = var.rds_identifier
    Project = "ai-financial-risk-platform"
  }
}
