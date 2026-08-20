# RDS Data Warehouse - Deployment Guide

Creates a real PostgreSQL RDS instance to serve as the "Data Warehouse"
stage in your architecture: Spark writes cleaned data here, and both
model training (`ml/src/train_from_rds.py`) and the dashboard read from
it.

**Current preferred path:** use Terraform in `terraform/rds.tf` for new
deployments. The CLI commands below are kept as a manual fallback and as
an explanation of what Terraform is creating.

**Cost, stated plainly:** `db.t3.micro` (the smallest instance) is
covered by the AWS Free Tier (750 hours/month) for the first 12 months
of a new AWS account. After that, or if your account is older than 12
months, it runs roughly $12-15/month continuously while it exists -
unlike Lambda or SNS, this is a real running server, not a per-use
service. Check your account's free tier status in the AWS Billing
Console before deciding whether to leave it running.

---

## Step 1: Find your current public IP

RDS needs a security group rule allowing your machine specifically to
connect - not the whole internet.

```powershell
(Invoke-WebRequest -Uri "http://ifconfig.me/ip").Content.Trim()
```

Note the IP this prints - you'll use it in Step 2.

---

## Step 2: Create a security group allowing Postgres from your IP only

```powershell
aws ec2 create-security-group --group-name afr-rds-sg --description "RDS access for AFR warehouse" --vpc-id vpc-03b3458b486ce902c --region us-east-1
```

Note the `GroupId` in the output, then (replace `YOUR_IP` with what Step 1 gave you):
```powershell
aws ec2 authorize-security-group-ingress --group-id <GroupId-from-above> --protocol tcp --port 5432 --cidr YOUR_IP/32 --region us-east-1
```

---

## Step 3: Create a DB subnet group (reuses the existing AFR VPC subnets)

```powershell
aws rds create-db-subnet-group --db-subnet-group-name afr-rds-subnet-group --db-subnet-group-description "AFR warehouse subnet group" --subnet-ids subnet-0a6e9a4222e1be154 subnet-01f486d278337f2f8 --region us-east-1
```

---

## Step 4: Create the RDS instance

Choose a real password now - don't paste it in chat with me (same reasoning as the API keys earlier). Substitute it directly into this command when you run it:

```powershell
aws rds create-db-instance --db-instance-identifier afr-warehouse --db-instance-class db.t3.micro --engine postgres --engine-version 16.4 --master-username afradmin --master-user-password "YOUR_CHOSEN_PASSWORD" --allocated-storage 20 --db-name afr_warehouse --vpc-security-group-ids <GroupId-from-Step-2> --db-subnet-group-name afr-rds-subnet-group --publicly-accessible --backup-retention-period 0 --region us-east-1
```

`--backup-retention-period 0` disables automated backups - fine for a
learning project, keeps cost/complexity down. `--publicly-accessible` is
required so your local machine (running Spark, training, and the
dashboard) can reach it - the security group from Step 2 is what
actually restricts who can connect, not this flag.

**This takes several minutes to provision.** Poll until it's ready:
```powershell
aws rds describe-db-instances --db-instance-identifier afr-warehouse --region us-east-1 --query "DBInstances[0].DBInstanceStatus"
```
Wait for `"available"`. Don't proceed until you see it - connecting before then will just time out.

Once available, get the connection endpoint:
```powershell
aws rds describe-db-instances --db-instance-identifier afr-warehouse --region us-east-1 --query "DBInstances[0].Endpoint.Address" --output text
```

---

## Step 5: Add the connection details to `.env`

```
RDS_HOST=<the endpoint from Step 4>
RDS_PORT=5432
RDS_DB_NAME=afr_warehouse
RDS_USERNAME=afradmin
RDS_PASSWORD=<the password you chose in Step 4>
```

---

## Step 6: Verify you can actually connect

```powershell
pip install psycopg2-binary
python -c "import psycopg2, os; from dotenv import load_dotenv; load_dotenv(); conn = psycopg2.connect(host=os.environ['RDS_HOST'], port=os.environ['RDS_PORT'], dbname=os.environ['RDS_DB_NAME'], user=os.environ['RDS_USERNAME'], password=os.environ['RDS_PASSWORD']); print('Connected successfully'); conn.close()"
```

**Do not move on to running Spark until this prints "Connected
successfully."** If it fails, the most common causes are: the instance
isn't `available` yet (re-check Step 4's status), your public IP changed
since Step 1 (re-run and update the security group rule), or a typo in
`.env`.

---

## Step 7: Run the Spark transformation (reads S3, writes to RDS)

Two separate Spark jobs, depending on what you want in the warehouse:

**Market data (recommended first - this data has never been transformed before):**
```powershell
pip install pyspark psycopg2-binary boto3
python spark/transform_market_data_to_rds.py --bucket ai-financial-risk-platform-632630731119
```
Needs raw snapshots already in S3 - run `python -m ingestion.run_pipeline`
at least once first if you haven't. **Result:** three RDS tables -
`market_yahoo`, `market_fred`, `market_exchange_rate`.

**Kaggle credit data (optional - this is already cleaned and already
trained the live SageMaker model; this just also puts it in the
warehouse):**
```powershell
python spark/transform_to_rds.py --bucket ai-financial-risk-platform-632630731119
```
**Result:** `credit_train`, `credit_test` tables.

## Step 8: Train from RDS instead of S3

```powershell
python ml/src/train_from_rds.py
```

---

## Stopping / cleaning up

**To stop billing without losing data** (RDS supports stopping, unlike most AWS resources):
```powershell
aws rds stop-db-instance --db-instance-identifier afr-warehouse --region us-east-1
```
Note: AWS auto-restarts a stopped RDS instance after 7 days if you don't
manually restart or delete it first - it's not a true "pause forever."

**To fully delete:**
```powershell
aws rds delete-db-instance --db-instance-identifier afr-warehouse --skip-final-snapshot --region us-east-1
```
