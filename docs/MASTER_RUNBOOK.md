# Master Runbook

This is the one document to follow start to finish. It walks through
your architecture diagram stage by stage, in order, with the exact
command for each step, what success looks like, and exactly where to
find the result.

**Folder structure is not physically renamed to match your diagram's
stage labels** - the project was already unzipped and set up under the
current names (`ingestion/`, `ml/`, `dashboard/`, `streaming/`), and
renaming now would break paths already in use without adding any real
value. Instead, the table below maps every diagram stage to its real
folder, so you always know where you are.

---

## PART 0: Verify SageMaker first (do this before anything else)

This is the core of the whole project and the one piece that must be
rock-solid. Run this any time you want a definitive answer independent
of everything else:

```powershell
python ml/src/verify_endpoint.py --endpoint afr-risk-endpoint-v4
```

**What success looks like:**
```
[1/3] Checking endpoint status for 'afr-risk-endpoint-v4'...
  Status: InService
  PASS: endpoint is InService
[2/3] Sending a real test prediction...
  Response: {'predictions': [0], 'risk_probabilities': [0.083...]}
  PASS: response has the expected shape
[3/3] Checking the risk probability is a sane value...
  risk_probability = 0.083...
  PASS: probability is in a valid range

==================================================
ALL CHECKS PASSED - SageMaker endpoint is healthy.
==================================================
```

If any line says FAIL, stop and paste the full output back before doing
anything else - everything downstream depends on this endpoint working.

---

## PART 1: Diagram stage -> real folder -> real AWS service

| # | Your diagram stage | What actually runs | Real AWS service(s) | Folder |
|---|---|---|---|---|
| 1 | Data Sources | Kaggle CSV (already in S3) + 3 live APIs | S3 | `ingestion/` |
| 2 | Data Ingestion | Local Apache Kafka (not MSK) for market data. **AWS Lambda (real)** for transaction generation, every 3 minutes via EventBridge | Lambda + EventBridge (live) | `streaming/` and `lambda_functions/` |
| 3 | Raw Data Storage | Raw API snapshots stored as JSON | **Amazon S3** | bucket path `data/external/` |
| 4 | Data Transformation | **Local PySpark** (not EMR) | none (local, no cluster) | `spark/transform_to_rds.py` |
| 5 | Processed Data Storage | Cleaned train/test written by Spark | **Amazon RDS (PostgreSQL)** | tables `credit_train`, `credit_test` |
| 6 | Data Warehouse | **Amazon RDS**, same instance as above - doubles as processed storage + warehouse | **Amazon RDS** (Terraform-managed once applied) | `terraform/rds.tf`, `docs/rds_warehouse.md` |
| 7 | Machine Learning | Trained Random Forest, real-time predictions. Can train from S3 (original) or from RDS (`train_from_rds.py`) | **Amazon SageMaker** | `ml/src/`, endpoint `afr-risk-endpoint-v4` |
| 8 | Fraud / Risk Alerts | Local Isolation Forest + email notification | **Amazon SNS** (Terraform-managed once applied) | `ingestion/fraud/`, `terraform/sns.tf` |
| 9 | Analysis | Web dashboard | none (local Streamlit) | `dashboard/app.py` |
| - | Terraform | Existing VPC/S3/SageMaker references plus cloud resources for RDS, Lambda, EventBridge, CloudWatch, SNS | AWS IaC | `terraform/` |
| - | CloudWatch | Used for debugging endpoint failures | **Amazon CloudWatch Logs** | (AWS Console, not a local folder) |

**Diagram adjustment:** the warehouse is RDS PostgreSQL instead of
Redshift. Local Spark writes to RDS, and `ml/src/train_from_rds.py` is
the RDS -> model-training path. The already-trained SageMaker endpoint
is still left protected from Terraform replacement unless you explicitly
import/manage it later.

---

## PART 2: One-time setup (skip if already done)

```powershell
cd Ai-Financial-Risk-Platform
pip install -r requirements.txt
copy .env.example .env
# edit .env: add FRED_API_KEY, EXCHANGERATE_API_KEY, SNS_TOPIC_ARN
pytest tests/ -v
python ml/src/compute_feature_baseline.py --bucket ai-financial-risk-platform-632630731119
```

**Result lands here:** `ml/models/feature_baseline.json` (local file).

---

## PART 3: Full run order, stage by stage

### Stage 1-3: Data Sources -> Ingestion -> Raw Storage (batch version, no Kafka)

```powershell
python -m ingestion.run_pipeline
```
**What happens:** fetches Yahoo/FRED/exchange rate, stores raw JSON to
S3, builds a demo feature vector, calls the SageMaker endpoint, stores
the result.
**Result lands here:** S3 bucket, `data/external/{yahoo,fred,exchange_rate}/`
and `predictions/demo/`.

### Stage 1-3: Same thing, but via local Kafka (matches your diagram's "Data Ingestion" box)

Requires Docker Desktop running:
```powershell
docker compose -f streaming/docker-compose.yml up -d
```
Wait ~15-20 seconds, then in two separate terminals:
```powershell
# Terminal A
python -m streaming.consume_market_data

# Terminal B
python -m streaming.produce_market_data
```
**Result lands here:** same S3 paths as above - Kafka is just the
transport, the storage/prediction logic is identical.
**Not yet verified against a real broker on your machine** - see
`docs/streaming_layer.md`.

### Stage 2: AWS Lambda transaction generation (real AWS, every 3 minutes)

Terraform now manages the Lambda function, IAM role, CloudWatch log group,
and EventBridge schedule.
Summary:
```powershell
cd terraform
copy terraform.tfvars.example terraform.tfvars
# edit terraform.tfvars: set rds_password, rds_allowed_cidr_blocks, optional sns_alert_email
terraform init
terraform apply

# Once transactions have accumulated (~30 min):
python -m ingestion.fraud.score_lambda_transactions --limit 200
```
**Result lands here:** S3 bucket `transactions/lambda/` (raw, written by
Lambda) and `alerts/fraud/` (after scoring) + your email inbox.

### Stage 4-6: Data Transformation -> RDS Warehouse (local Spark, real RDS)

Terraform creates the RDS instance and outputs the connection details.
Summary:
```powershell
cd terraform
terraform output rds_endpoint
terraform output sns_topic_arn

# Add RDS_HOST, RDS_PASSWORD, SNS_TOPIC_ARN etc. to .env

pip install pyspark psycopg2-binary
python spark/transform_to_rds.py --bucket ai-financial-risk-platform-632630731119
```
**Result lands here:** two tables in RDS - `credit_train`, `credit_test`.
**Not yet verified against a real RDS instance** - the transformation
logic itself (cleaning, outlier clipping, stratified split) was tested
locally against fake data and confirmed correct; only the final JDBC
write to a live database is untested, since no RDS instance existed
when this was built.

Train from the warehouse instead of S3 (optional):
```powershell
python ml/src/train_from_rds.py
```

### Stage 4-5: Data Transformation -> Processed Storage (original S3-only path, still works)

Already done - your `train.csv`/`test.csv` exist in S3 from earlier
work. To regenerate from scratch (optional, not required):
```powershell
python ml/src/preprocessing.py --bucket ai-financial-risk-platform-632630731119
```
**Result lands here:** S3 bucket, `data/processed/train.csv` and `test.csv`.

### Stage 7: Machine Learning (the core deliverable - already live)

Already trained and deployed. To re-verify:
```powershell
python ml/src/verify_endpoint.py --endpoint afr-risk-endpoint-v4
```
To test with varied realistic applicants instead of one fixed row:
```powershell
python ingestion/generate_synthetic_customers.py --bucket ai-financial-risk-platform-632630731119 --count 20 --mode sample --output synthetic_customers.json
python ingestion/score_synthetic_customers.py --input synthetic_customers.json
```
**Result lands here:** printed summary in your terminal (risk range,
mean) + S3 bucket, `predictions/real/`.

### Stage 8: Fraud / Risk Alerts

Batch version (simplest, run this first):
```powershell
python -m ingestion.fraud.run_fraud_pipeline --transactions 200 --accounts 10
```
Streaming version (via Kafka, matches your diagram more closely):
```powershell
# Terminal A
python -m streaming.consume_transactions --warmup-size 100 --window-size 200 --rescore-every 20

# Terminal B
python -m streaming.produce_transactions --count 500 --delay 0.05
```
**Result lands here:** printed `[ALERT]` lines in your terminal, S3
bucket `alerts/fraud/`, and an email in your inbox (SNS).

### Stage 9: Analysis

```powershell
streamlit run dashboard/app.py
```
**Result lands here:** opens automatically in your browser, usually
`http://localhost:8501`. Five tabs: Risk Prediction, Market Data, Model
Metrics, Prediction History, Fraud Alerts.

---

## PART 4: When is it "finished"?

There's no single finish line - each stage produces its own result
independently. The dashboard (Stage 9) is the one place that pulls
everything together visually, so a reasonable way to think about it:

**You're "done" when you can open the dashboard and see real data in
all five tabs** - a manual prediction returning a probability, market
snapshots from today, your model's real metrics, a history of stored
predictions, and at least one fraud alert. That's the point where every
stage has been exercised at least once and the results are visible in
one place.

---

## PART 5: Where every result lives (quick reference)

| What you ran | Where to look |
|---|---|
| `verify_endpoint.py` | Your terminal, immediately |
| `run_pipeline.py` | Terminal + S3 `data/external/` + S3 `predictions/demo/` |
| `generate_synthetic_customers.py` + `score_synthetic_customers.py` | Terminal + S3 `predictions/real/` |
| `run_fraud_pipeline.py` | Terminal + S3 `alerts/fraud/` + your email inbox |
| Lambda (`transactions/lambda/`) + `score_lambda_transactions.py` | Terminal + S3 `transactions/lambda/` + S3 `alerts/fraud/` + your email inbox |
| `streaming/produce_*` + `streaming/consume_*` | Terminal (both windows) + same S3 paths as above |
| `streamlit run dashboard/app.py` | Browser at `localhost:8501` |

---

## If something breaks

Paste the full error output back, the same way we debugged the
SageMaker endpoint deployment earlier - don't summarize or guess at
what went wrong. Most issues so far have been: a version mismatch
(numpy/scikit-learn), a stale kernel/import cache, or a naming collision
(the `kafka/` folder rename). All are documented with their fixes in
`docs/known_issues.md`.
