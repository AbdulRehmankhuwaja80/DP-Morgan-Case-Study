# AI Financial Risk Platform

**New here or feeling lost? Start with `docs/MASTER_RUNBOOK.md` instead
of this file** - it walks through the entire project in the order your
architecture diagram shows, stage by stage, with exact commands and
exactly where each result lands. This README is the reference; the
runbook is the walkthrough.

An AWS-based financial risk analytics platform: collects historical credit
data, trains a Random Forest classifier, deploys it to a SageMaker
real-time endpoint, and demonstrates an external-API ingestion pipeline
feeding into that endpoint.

## Current status

| Component | Status |
|---|---|
| S3 bucket + structure | Live (`ai-financial-risk-platform-632630731119`) |
| VPC / subnets / IGW / route table / security group | Live |
| IAM execution role | Live |
| Model training (sklearn 1.2.2, ROC-AUC ≈0.864, recall ≈0.69) | Verified |
| Model packaging (`deployment_model.tar.gz`) | Verified correct structure |
| SageMaker endpoint | **Live and InService**: `afr-risk-endpoint-v4` |
| Endpoint tested against real data | **Verified** - correct prediction on a real test row |
| External API ingestion (this scaffold) | Generated, **not yet run against live AWS** - needs your API keys |
| Dashboard (this scaffold) | Generated, **not yet run** |
| Terraform | Cloud resources for RDS, Lambda, EventBridge, CloudWatch, SNS + read-only references to existing S3/VPC/SageMaker role - **not yet applied here** |

**Important:** the code in this repository was generated to formalize and
extend work already verified working live in AWS (via SageMaker Studio +
the AWS CLI, in an iterative debugging session - see
`docs/known_issues.md`). The `ingestion/`, `dashboard/`, and `terraform/`
pieces are new and have only been tested locally (unit tests, no live AWS
calls) - you'll need to run them against your real account and report
back anything that breaks, the same way we debugged the endpoint.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# edit .env: add your FRED_API_KEY and EXCHANGERATE_API_KEY (both free, links in .env.example)
```

Run tests (no AWS access required):
```bash
pytest tests/ -v
```

## Project structure

```
Ai-Financial-Risk-Platform/
├── ingestion/              # External API fetchers + feature mapping + pipeline orchestration
│   ├── config.py            # env-var based settings, never hardcoded keys
│   ├── fetch_yahoo_finance.py
│   ├── fetch_fred.py
│   ├── fetch_exchange_rate.py
│   ├── feature_mapper.py    # the section-19 limitation, handled honestly - see docs/
│   ├── invoke_endpoint.py
│   ├── s3_utils.py
│   └── run_pipeline.py      # orchestrates the full fetch -> predict -> store flow
├── ml/
│   └── src/
│       ├── preprocessing.py       # spec section 9
│       ├── train.py               # spec section 10, version-pinned to sklearn 1.2.2
│       ├── evaluate.py            # spec section 6/10 metrics
│       ├── inference.py           # the EXACT verified-working SageMaker entrypoint
│       ├── package_model.py       # builds + verifies deployment_model.tar.gz
│       ├── predict.py             # local offline prediction helper
│       └── compute_feature_baseline.py  # real medians from train.csv, feeds feature_mapper.py
├── dashboard/
│   └── app.py                # Streamlit: prediction, market data, metrics, history, fraud alerts
├── terraform/                # IaC as read-only data sources (see terraform/sagemaker.tf header)
├── docs/
│   ├── known_issues.md               # real debugging history from this project
│   ├── feature_mapping_limitation.md
│   └── fraud_detection_module.md     # why fraud detection is a separate local model
├── tests/                    # unit tests, no live AWS access needed - all passing
├── requirements.txt
├── .env.example
└── .gitignore
```

## Running the pieces

### 1. Compute the feature baseline (once, before using the demo pipeline)
```bash
python ml/src/compute_feature_baseline.py --bucket ai-financial-risk-platform-632630731119
```

### 2. Run the ingestion pipeline (demo path - see docs/feature_mapping_limitation.md)
```bash
python -m ingestion.run_pipeline
```
This fetches live market data, stores it in S3, builds a clearly-labeled
demo feature vector (training-set baseline, not derived from market
data), calls the SageMaker endpoint, and stores the result.

### 3. Launch the dashboard
```bash
streamlit run dashboard/app.py
```

### 4. Re-run evaluation (optional, refreshes dashboard metrics)
```bash
python ml/src/evaluate.py --bucket ai-financial-risk-platform-632630731119 \
    --model-path random_forest_risk_model.joblib
```

### 5. Terraform (cloud infrastructure)
```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars
# edit terraform.tfvars: rds_password, rds_allowed_cidr_blocks, optional sns_alert_email
terraform init
terraform plan
terraform apply
```
This provisions the cloud pieces from the architecture that are not local:
RDS PostgreSQL, SNS, Lambda, EventBridge, and CloudWatch logs. Kafka and
Spark remain local runtime components.

### 6. Fraud detection (separate, local module - no new AWS infrastructure)
```bash
python -m ingestion.fraud.run_fraud_pipeline --transactions 2000 --accounts 50
```
Generates synthetic transactions, scores them with a local Isolation
Forest, raises alerts for flagged ones, and stores results to S3 for the
dashboard's "Fraud Alerts" tab. This is intentionally a **separate model**
from the credit-risk endpoint - see `docs/fraud_detection_module.md` for
why transaction fraud can't honestly be scored by the credit model.

### 7. Local Kafka streaming layer (optional - see docs/streaming_layer.md)
```bash
docker compose -f streaming/docker-compose.yml up -d
python -m streaming.consume_transactions   # terminal 1
python -m streaming.produce_transactions   # terminal 2
```
Runs the same fraud detection and demo-prediction logic event-driven,
via a locally-run Kafka broker, instead of Amazon MSK - same
architectural pattern, zero ongoing AWS cost. **Not yet verified against
a real broker** (no Docker in the environment this was built in) - see
docs/streaming_layer.md for exactly what is and isn't confirmed working.

## Cost control

The live endpoint (`afr-risk-endpoint-v4`, `ml.t2.medium`) bills roughly
$0.05/hr while running. To stop billing when you're done testing:
```bash
aws sagemaker delete-endpoint --endpoint-name afr-risk-endpoint-v4 --region us-east-1
```
(Keeps the endpoint config and model, so you can recreate the endpoint
quickly later without repackaging anything.)

## Known issues & debugging history

See `docs/known_issues.md` for the real incidents hit and resolved during
this project (archive format, sklearn version mismatch, quota
discrepancy, endpoint/config naming drift) - useful both as a debugging
reference and as documentation of the engineering process for a capstone
writeup.
