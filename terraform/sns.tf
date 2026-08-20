/*
  sns.tf

  SNS is the cloud alert target used by ingestion/fraud/alerts.py. Export the
  topic ARN to SNS_TOPIC_ARN in .env so local fraud scoring can publish alerts.
*/

resource "aws_sns_topic" "fraud_risk_alerts" {
  name = var.sns_topic_name

  tags = {
    Project = "ai-financial-risk-platform"
  }
}

resource "aws_sns_topic_subscription" "alert_email" {
  count     = var.sns_alert_email == "" ? 0 : 1
  topic_arn = aws_sns_topic.fraud_risk_alerts.arn
  protocol  = "email"
  endpoint  = var.sns_alert_email
}
