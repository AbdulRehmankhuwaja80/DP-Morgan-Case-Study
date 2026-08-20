# Known Issues & Debugging History

Real incidents encountered and resolved during this project. Kept as
documentation because the debugging process is itself part of the
engineering work, not just the end result.

## 1. Raw `.joblib` uploaded instead of a `tar.gz` archive

**Symptom:** `afr-risk-endpoint` and `afr-risk-endpoint-v2` failed with:
```
Failed to extract model data archive from URL "...random_forest_risk_model.joblib".
Please ensure that the object located at the URL is a valid tar.gz archive.
```

**Cause:** SageMaker's `ModelDataUrl` must point to a `.tar.gz` archive,
never a raw pickle/joblib file.

**Fix:** Package `model.joblib` + `inference.py` into `deployment_model.tar.gz`
with both files at the archive root (see `ml/src/package_model.py`, which
verifies the archive structure before allowing upload).

## 2. scikit-learn version mismatch between training and serving

**Symptom:** `afr-risk-endpoint-v3` failed the container ping health
check with:
```
ValueError: node array from the pickle has an incompatible dtype:
- expected: [...] (no missing_go_to_left field)
- got: [..., 'missing_go_to_left']
```

**Cause:** The model was trained under scikit-learn 1.7.2, but the
SageMaker `sagemaker-scikit-learn:1.2-1-cpu-py3` serving container only
has scikit-learn 1.2 installed. The `missing_go_to_left` field was added
to the internal `Tree` pickle format in scikit-learn 1.3 - pickled tree
objects are not forward/backward compatible across that boundary.

**Fix:** Pin `scikit-learn==1.2.2` in the training environment (matching
the serving container) and retrain. `ml/src/train.py` asserts the active
scikit-learn version at runtime specifically to prevent this from
recurring silently.

**Gotcha encountered while fixing this:** after `pip install
scikit-learn==1.2.2`, `import sklearn; print(sklearn.__version__)` still
printed `1.7.2` in the same notebook session. This was NOT a broken
install - Python caches imported modules for the life of a kernel
process, so a package change on disk doesn't take effect until the kernel
restarts. Restarting the kernel resolved it immediately. Always restart
the kernel after changing a package version mid-session.

## 3. `ml.m5.large` endpoint quota showed 4.0 but creation failed with limit 0

**Symptom:** `aws service-quotas list-service-quotas` reported
`ml.m5.large for endpoint usage` at `Value: 4.0`, but
`create_endpoint` failed with:
```
ResourceLimitExceeded: The account-level service limit 'ml.m5.large for
endpoint usage' is 0 Instances
```

**Cause:** unresolved discrepancy between the reported quota value and
the actually enforced limit at request time. Possibly a display/caching
nuance in the Service Quotas API, or the quota changed between the two
checks.

**Fix (workaround, not root-cause resolution):** deployed on
`ml.t2.medium` instead, which had confirmed working quota from an earlier
successful (if later model-level-failed) endpoint creation. This also
aligns with spec section 24's cost-control guidance for a learning
account. Revisit `ml.m5.large` quota directly with AWS Support if a
larger instance type is needed later.

## 4. Endpoint name / endpoint config name mismatches

**Observation:** `afr-risk-endpoint-v2` was actually running
`afr-risk-endpoint-config` (not `-config-v2`), and `afr-risk-endpoint-v3`
was running `afr-risk-endpoint-config-v2` (not `-config-v3`) - version
suffixes had drifted out of sync between endpoints and their configs
during rapid iteration.

**Lesson:** always `describe_endpoint_config` to confirm which model a
config actually points to, rather than trusting the config's name alone -
names are just labels and can drift from what they describe.

## 5. `AttributeError: module 'sagemaker' has no attribute 'Session'`

**Symptom:** `sagemaker.Session()` failed even though `sagemaker.__file__`
resolved to the correct installed package path (not a shadowed import).

**Cause:** unresolved - likely an unusually old or partially-initialized
install of the `sagemaker` SDK in that environment.

**Workaround used throughout this project:** avoid the `sagemaker` SDK
entirely for model/endpoint management and use plain `boto3` (`sagemaker`
and `sagemaker-runtime` clients) instead. This sidesteps the issue and
keeps one fewer dependency in the critical path.
