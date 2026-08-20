# Lambda Transaction Generator - Deployment Guide

Deploys `lambda_functions/generate_transaction_lambda.py` to run on a
3-minute schedule via EventBridge, storing one synthetic transaction per
invocation to S3 under `transactions/lambda/`.

**Current preferred path:** use Terraform in `terraform/lambda.tf` for new
deployments. The CLI commands below are kept as a manual fallback and as
an explanation of what Terraform is creating.

**Important limitation, stated plainly:** Lambda cannot reach a Kafka
broker running on your laptop (no public network path to `localhost`).
So this is intentionally a separate producer from the Kafka/market-data
side - Lambda generates transactions and writes straight to S3; nothing
here talks to Kafka.

Run every command below from the project root, in order. Each has a
verification step - don't skip ahead if one fails.

---

## Step 1: Create the IAM role Lambda will run as

Save this trust policy to `lambda_functions/trust-policy.json`:
```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {"Service": "lambda.amazonaws.com"},
      "Action": "sts:AssumeRole"
    }
  ]
}
```

Create the role:
```powershell
aws iam create-role --role-name afr-lambda-transaction-generator-role --assume-role-policy-document file://lambda_functions/trust-policy.json
```

Attach basic execution permissions (lets Lambda write its own logs to CloudWatch):
```powershell
aws iam attach-role-policy --role-name afr-lambda-transaction-generator-role --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
```

Save this S3 write policy to `lambda_functions/s3-write-policy.json`
(replace the account ID if different):
```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": "s3:PutObject",
      "Resource": "arn:aws:s3:::ai-financial-risk-platform-632630731119/transactions/lambda/*"
    }
  ]
}
```

Attach it:
```powershell
aws iam put-role-policy --role-name afr-lambda-transaction-generator-role --policy-name afr-lambda-s3-write --policy-document file://lambda_functions/s3-write-policy.json
```

**Verify:**
```powershell
aws iam get-role --role-name afr-lambda-transaction-generator-role
```
Note the `Arn` in the output - you'll need it in Step 2.

IAM roles can take 10-15 seconds to propagate before Lambda can actually
assume them. If Step 2's `create-function` fails with an assume-role
error, wait 15 seconds and retry.

---

## Step 2: Package and create the Lambda function

Zip the function (no dependencies to bundle - only stdlib + boto3, which
Lambda provides automatically):
```powershell
Compress-Archive -Path lambda_functions\generate_transaction_lambda.py -DestinationPath lambda_functions\function.zip -Force
```

Create the function (replace the role ARN with what Step 1 gave you):
```powershell
aws lambda create-function --function-name afr-generate-transaction --runtime python3.12 --role arn:aws:iam::632630731119:role/afr-lambda-transaction-generator-role --handler generate_transaction_lambda.lambda_handler --zip-file fileb://lambda_functions/function.zip --environment "Variables={S3_BUCKET=ai-financial-risk-platform-632630731119}" --timeout 30 --region us-east-1
```

**Verify:**
```powershell
aws lambda get-function --function-name afr-generate-transaction --region us-east-1
```
Look for `"State": "Active"`.

**Test it manually once, before scheduling anything:**
```powershell
aws lambda invoke --function-name afr-generate-transaction --region us-east-1 lambda_output.json
type lambda_output.json
```
Expect `"StatusCode": 200` and a body containing a `transaction_id`.

Then confirm it actually landed in S3:
```powershell
aws s3 ls s3://ai-financial-risk-platform-632630731119/transactions/lambda/ --recursive
```
You should see one new object.

**Do not proceed to Step 3 until this manual invoke succeeds.** If it
fails, paste the full error - a common cause is the IAM role not having
propagated yet (wait and retry) or a typo in the S3 bucket name in the
`--environment` flag.

---

## Step 3: Schedule it with EventBridge (every 3 minutes)

Create the schedule rule:
```powershell
aws events put-rule --name afr-generate-transaction-every-3min --schedule-expression "rate(3 minutes)" --region us-east-1
```

Grant EventBridge permission to invoke your Lambda:
```powershell
aws lambda add-permission --function-name afr-generate-transaction --statement-id afr-eventbridge-invoke --action lambda:InvokeFunction --principal events.amazonaws.com --source-arn arn:aws:events:us-east-1:632630731119:rule/afr-generate-transaction-every-3min --region us-east-1
```

Connect the rule to the function:
```powershell
aws events put-targets --rule afr-generate-transaction-every-3min --targets "Id"="1","Arn"="arn:aws:lambda:us-east-1:632630731119:function:afr-generate-transaction" --region us-east-1
```

**Verify it's actually running:** wait 6-7 minutes (so at least 2 scheduled invocations have happened), then:
```powershell
aws s3 ls s3://ai-financial-risk-platform-632630731119/transactions/lambda/ --recursive
```
Object count should have grown beyond your one manual test invocation.

---

## Step 4: Score what Lambda has generated

Once you have at least 10 transactions accumulated (roughly 30 minutes
of running, or run Step 2's manual invoke a few more times to speed this
up):
```powershell
python -m ingestion.fraud.score_lambda_transactions --limit 200
```
This reads everything under `transactions/lambda/`, scores it with the
same Isolation Forest logic as the batch fraud pipeline, raises alerts
for anything flagged (console + S3 + email if SNS is configured), and
reports precision/recall against the patterns Lambda deliberately
injected.

---

## Stopping / cleaning up

**To stop new transactions without deleting anything** (pause billing-relevant activity, keep the function for later):
```powershell
aws events disable-rule --name afr-generate-transaction-every-3min --region us-east-1
```

**To fully remove everything:**
```powershell
aws events remove-targets --rule afr-generate-transaction-every-3min --ids "1" --region us-east-1
aws events delete-rule --name afr-generate-transaction-every-3min --region us-east-1
aws lambda delete-function --function-name afr-generate-transaction --region us-east-1
aws iam delete-role-policy --role-name afr-lambda-transaction-generator-role --policy-name afr-lambda-s3-write
aws iam detach-role-policy --role-name afr-lambda-transaction-generator-role --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
aws iam delete-role --role-name afr-lambda-transaction-generator-role
```

## Cost note

Lambda's free tier is 1 million requests/month and 400,000 GB-seconds of
compute. A 3-minute schedule is 480 invocations/day (~14,400/month) at
well under 1 second each - this stays inside the free tier by a wide
margin. EventBridge scheduled rules are also free at this volume.
