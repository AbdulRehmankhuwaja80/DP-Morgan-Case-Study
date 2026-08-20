"""
app.py

Streamlit dashboard (spec section 21). Shows:
  - Risk prediction + risk probability (manual real-record test panel)
  - Customer/transaction information (the manual input form)
  - API market information (latest fetched snapshot)
  - Model metrics (loaded from S3, written by ml/src/evaluate.py)
  - Risk trends + prediction history (loaded from S3 predictions/ prefix)

Run:
    streamlit run dashboard/app.py
"""

import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

# Allow running `streamlit run dashboard/app.py` from the project root
sys.path.append(str(Path(__file__).parent.parent))

from ingestion.config import S3_BUCKET, SAGEMAKER_ENDPOINT_NAME
from ingestion.feature_mapper import FEATURE_COLUMNS
from ingestion.invoke_endpoint import invoke
from ingestion.s3_utils import download_json, list_keys

st.set_page_config(page_title="AI Financial Risk Platform", layout="wide")
st.title("AI Financial Risk Platform")
st.caption(f"Endpoint: `{SAGEMAKER_ENDPOINT_NAME}`  |  Bucket: `{S3_BUCKET}`")

tab_predict, tab_market, tab_metrics, tab_history, tab_fraud, tab_warehouse = st.tabs(
    ["Risk Prediction", "Market Data", "Model Metrics", "Prediction History", "Fraud Alerts", "Data Warehouse"]
)

# ---------------------------------------------------------------------------
# TAB 1: Risk prediction - real record input, sent straight to the endpoint
# ---------------------------------------------------------------------------
with tab_predict:
    st.subheader("Test a Real Customer Record")
    st.caption(
        "Enter actual credit-record values below. This is the ONLY path "
        "that produces a meaningful prediction - see the Market Data tab "
        "for why market/API data cannot substitute for these fields."
    )

    with st.form("customer_form"):
        col1, col2 = st.columns(2)
        with col1:
            revolving_util = st.number_input("Revolving Utilization of Unsecured Lines", min_value=0.0, value=0.3, step=0.01)
            age = st.number_input("Age", min_value=18, max_value=110, value=40)
            late_30_59 = st.number_input("Number of Time 30-59 Days Past Due", min_value=0, value=0)
            debt_ratio = st.number_input("Debt Ratio", min_value=0.0, value=0.3, step=0.01)
            monthly_income = st.number_input("Monthly Income", min_value=0.0, value=5000.0, step=100.0)
        with col2:
            open_credit_lines = st.number_input("Number of Open Credit Lines and Loans", min_value=0, value=8)
            late_90 = st.number_input("Number of Times 90 Days Late", min_value=0, value=0)
            real_estate_loans = st.number_input("Number of Real Estate Loans or Lines", min_value=0, value=1)
            late_60_89 = st.number_input("Number of Time 60-89 Days Past Due", min_value=0, value=0)
            dependents = st.number_input("Number of Dependents", min_value=0, value=0)

        submitted = st.form_submit_button("Get Risk Prediction")

    if submitted:
        features = [
            revolving_util, age, late_30_59, debt_ratio, monthly_income,
            open_credit_lines, late_90, real_estate_loans, late_60_89, dependents,
        ]
        try:
            with st.spinner("Calling SageMaker endpoint..."):
                result = invoke(features)
            pred_class = result["predictions"][0]
            pred_prob = result["risk_probabilities"][0]

            c1, c2 = st.columns(2)
            c1.metric("Risk Class", "High Risk" if pred_class == 1 else "Low Risk")
            c2.metric("Risk Probability", f"{pred_prob:.1%}")

            st.json(result)
        except Exception as e:
            st.error(f"Prediction failed: {e}")

# ---------------------------------------------------------------------------
# TAB 2: Market data - latest fetched API snapshots (context only, not fed
# into the model - see feature_mapper.py's documented limitation)
# ---------------------------------------------------------------------------
with tab_market:
    st.subheader("Latest External Market Snapshots")
    st.caption(
        "These values come from Yahoo Finance / FRED / exchange rate APIs "
        "via ingestion/run_pipeline.py. They provide market context only - "
        "they are NOT used as model input, since there is no valid mapping "
        "from market data to the individual credit-bureau features the "
        "model was trained on."
    )

    for source, prefix in [
        ("Yahoo Finance", "data/external/yahoo"),
        ("FRED", "data/external/fred"),
        ("Exchange Rate", "data/external/exchange_rate"),
    ]:
        st.markdown(f"**{source}**")
        try:
            keys = sorted(list_keys(prefix), reverse=True)
            if not keys:
                st.info(f"No {source} snapshots found yet. Run `python -m ingestion.run_pipeline`.")
                continue
            latest = download_json(keys[0])
            st.json(latest)
        except Exception as e:
            st.warning(f"Could not load {source} data: {e}")

# ---------------------------------------------------------------------------
# TAB 3: Model metrics - loaded from S3, written by ml/src/evaluate.py
# ---------------------------------------------------------------------------
with tab_metrics:
    st.subheader("Model Evaluation Metrics")
    try:
        metrics = download_json("models/metrics.json")

        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Accuracy", f"{metrics['accuracy']:.3f}")
        c2.metric("Precision", f"{metrics['precision']:.3f}")
        c3.metric("Recall (class 1)", f"{metrics['recall']:.3f}")
        c4.metric("F1-score", f"{metrics['f1_score']:.3f}")
        c5.metric("ROC-AUC", f"{metrics['roc_auc']:.3f}")

        st.markdown("**Confusion Matrix**")
        st.dataframe(pd.DataFrame(
            metrics["confusion_matrix"],
            columns=["Predicted 0", "Predicted 1"],
            index=["Actual 0", "Actual 1"],
        ))

        st.markdown("**Feature Importance**")
        fi = pd.Series(metrics["feature_importance"]).sort_values(ascending=True)
        st.bar_chart(fi)

        st.caption(f"Evaluated at: {metrics['evaluated_at']}")
    except Exception as e:
        st.info(
            f"No metrics found yet ({e}). Run `python ml/src/evaluate.py` "
            f"to generate models/metrics.json."
        )

# ---------------------------------------------------------------------------
# TAB 4: Prediction history + risk trend
# ---------------------------------------------------------------------------
with tab_history:
    st.subheader("Prediction History")
    try:
        keys = sorted(list_keys("predictions/"), reverse=True)[:50]
        if not keys:
            st.info("No predictions stored yet. Run `python -m ingestion.run_pipeline` or submit a prediction above.")
        else:
            rows = []
            for key in keys:
                record = download_json(key)
                pred = record.get("prediction", {})
                rows.append({
                    "key": key,
                    "predicted_at": record.get("predicted_at"),
                    "is_demo": record.get("is_demo"),
                    "risk_class": pred.get("predictions", [None])[0],
                    "risk_probability": pred.get("risk_probabilities", [None])[0],
                })
            df = pd.DataFrame(rows)
            st.dataframe(df, use_container_width=True)

            if "risk_probability" in df.columns and df["risk_probability"].notna().any():
                st.markdown("**Risk Probability Trend**")
                trend_df = df.dropna(subset=["risk_probability"]).iloc[::-1]
                st.line_chart(trend_df.set_index("predicted_at")["risk_probability"])
    except Exception as e:
        st.warning(f"Could not load prediction history: {e}")

# ---------------------------------------------------------------------------
# TAB 5: Fraud alerts - SEPARATE from the credit-risk model. Reads results
# produced by ingestion/fraud/run_fraud_pipeline.py (local Isolation Forest,
# never calls the SageMaker endpoint - see ingestion/fraud/scorer.py).
# ---------------------------------------------------------------------------
with tab_fraud:
    st.subheader("Suspicious Transaction Alerts")
    st.caption(
        "Generated by a separate, local Isolation Forest anomaly detector "
        "(ingestion/fraud/) trained on synthetic transaction data - this "
        "does NOT use the credit-risk SageMaker endpoint, since transaction "
        "fraud needs different features than individual credit history. "
        "Run `python -m ingestion.fraud.run_fraud_pipeline` to generate data."
    )

    try:
        run_keys = sorted(list_keys("fraud_runs/summary"), reverse=True)
        if run_keys:
            latest_run = download_json(run_keys[0])
            c1, c2, c3 = st.columns(3)
            c1.metric("Transactions Scored", latest_run["n_transactions"])
            c2.metric("Flagged", latest_run["n_flagged"])
            c3.metric("Alerts Raised", latest_run["n_alerts"])

            ev = latest_run["evaluation"]
            st.caption(
                f"Detection quality vs. injected test patterns (demo-only, since "
                f"real fraud rarely has ground truth): "
                f"precision {ev['precision']:.2f}, recall {ev['recall']:.2f}, "
                f"F1 {ev['f1_score']:.2f}"
            )
        else:
            st.info("No fraud pipeline runs found yet.")
    except Exception as e:
        st.info(f"No fraud run summary found yet ({e}).")

    st.markdown("**Recent Alerts**")
    try:
        alert_keys = sorted(list_keys("alerts/fraud"), reverse=True)[:10]
        if not alert_keys:
            st.info("No alerts stored yet.")
        else:
            all_alerts = []
            for key in alert_keys:
                batch = download_json(key)
                all_alerts.extend(batch.get("alerts", []))
            if all_alerts:
                alerts_df = pd.DataFrame(all_alerts).sort_values("anomaly_score", ascending=False)
                st.dataframe(alerts_df, use_container_width=True)
            else:
                st.info("No individual alerts in recent batches.")
    except Exception as e:
        st.warning(f"Could not load alerts: {e}")

# ---------------------------------------------------------------------------
# TAB 6: Data Warehouse - reads directly from RDS (populated by
# spark/transform_to_rds.py). This is the "Data Warehouse -> Analysis"
# leg of the architecture, separate from the S3-backed tabs above.
# ---------------------------------------------------------------------------
with tab_warehouse:
    st.subheader("Data Warehouse (RDS)")
    st.caption(
        "Reads directly from the RDS warehouse populated by "
        "spark/transform_to_rds.py - separate from the S3 data the other "
        "tabs use. See docs/rds_warehouse.md for setup."
    )

    try:
        import psycopg2
        from ingestion.config import RDS_DB_NAME, RDS_HOST, RDS_PASSWORD, RDS_PORT, RDS_USERNAME

        if not RDS_HOST or not RDS_PASSWORD:
            st.info(
                "RDS is not configured yet (RDS_HOST/RDS_PASSWORD missing "
                "from .env). See docs/rds_warehouse.md to set it up."
            )
        else:
            conn = psycopg2.connect(
                host=RDS_HOST, port=RDS_PORT, dbname=RDS_DB_NAME,
                user=RDS_USERNAME, password=RDS_PASSWORD, connect_timeout=5,
            )
            try:
                st.markdown("**Market Data Tables** (populated by `spark/transform_market_data_to_rds.py`)")
                any_market_table = False
                for table, label in [
                    ("market_yahoo", "Yahoo Finance"),
                    ("market_fred", "FRED"),
                    ("market_exchange_rate", "Exchange Rate"),
                ]:
                    try:
                        count = pd.read_sql(f"SELECT COUNT(*) as n FROM {table}", conn)["n"][0]
                        st.write(f"{label}: {int(count)} rows")
                        any_market_table = True
                    except Exception:
                        st.write(f"{label}: table not created yet")
                if not any_market_table:
                    st.caption("Run spark/transform_market_data_to_rds.py to populate these.")

                st.markdown("---")
                st.markdown("**Credit Dataset Tables** (populated by `spark/transform_to_rds.py`, optional)")
                try:
                    train_count = pd.read_sql("SELECT COUNT(*) as n FROM credit_train", conn)["n"][0]
                    test_count = pd.read_sql("SELECT COUNT(*) as n FROM credit_test", conn)["n"][0]
                    class_balance = pd.read_sql(
                        'SELECT "SeriousDlqin2yrs" as class, COUNT(*) as count FROM credit_train GROUP BY "SeriousDlqin2yrs"',
                        conn,
                    )

                    c1, c2 = st.columns(2)
                    c1.metric("Rows in credit_train", int(train_count))
                    c2.metric("Rows in credit_test", int(test_count))

                    st.markdown("Class Balance (credit_train)")
                    st.bar_chart(class_balance.set_index("class"))
                except Exception:
                    st.caption(
                        "credit_train/credit_test not created yet - optional, "
                        "run spark/transform_to_rds.py if you want the Kaggle "
                        "dataset in the warehouse too."
                    )
            finally:
                conn.close()
    except Exception as e:
        st.info(
            f"Could not connect to RDS ({e}). Either it isn't set up yet, "
            f"or no tables have been created - see docs/rds_warehouse.md."
        )
