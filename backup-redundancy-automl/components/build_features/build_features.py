import argparse
import pandas as pd
import numpy as np
from datetime import datetime, timezone

def safe_to_datetime(s):
    return pd.to_datetime(s, errors="coerce", utc=True)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs-in", required=True)
    ap.add_argument("--activity-in", required=True)
    ap.add_argument("--features-out", required=True)
    args = ap.parse_args()

    jobs = pd.read_parquet(args.jobs_in)
    act = pd.read_parquet(args.activity_in)

    # Minimal normalization
    if "TimeGenerated" in jobs.columns:
        jobs["TimeGenerated"] = safe_to_datetime(jobs["TimeGenerated"])
    if "TimeGenerated" in act.columns:
        act["TimeGenerated"] = safe_to_datetime(act["TimeGenerated"])

    # Derive a "protected item key" – you may replace with BackupItemUniqueId if present.
    # In AzureDiagnostics, it's often embedded inside Properties json.
    # Keep it simple: use ResourceId as grouping key for now.
    jobs["ItemKey"] = jobs.get("ResourceId")

    # Outcomes
    jobs["IsSuccess"] = (jobs.get("ResultType", "").astype(str).str.lower() == "success").astype(int)
    jobs["IsFailure"] = (jobs.get("ResultType", "").astype(str).str.lower() == "failed").astype(int)

    # Duration
    if "DurationMs" in jobs.columns:
        jobs["DurationMs"] = pd.to_numeric(jobs["DurationMs"], errors="coerce")

    # Window features (example: last 30 days from max timestamp in extract)
    tmax = jobs["TimeGenerated"].max()
    if pd.isna(tmax):
        raise ValueError("No TimeGenerated data in jobs extract. Check table / KQL.")

    window_start = tmax - pd.Timedelta(days=30)
    w = jobs[jobs["TimeGenerated"] >= window_start].copy()

    agg = w.groupby("ItemKey").agg(
        job_count=("ItemKey", "size"),
        success_rate=("IsSuccess", "mean"),
        failure_count=("IsFailure", "sum"),
        avg_duration_ms=("DurationMs", "mean"),
        last_job_time=("TimeGenerated", "max"),
    ).reset_index()

    # Placeholder for environment/workload_type – typically from tags (Resource Graph export).
    # For now: default unknown; you’ll join later or enrich here if you add inventory extract.
    agg["environment"] = "unknown"
    agg["workload_type"] = "unknown"

    # Cost model placeholders (you can compute from your equations once you include VM size, retention, rates)
    # These columns help AutoML learn cost-sensitive boundaries.
    agg["estimated_monthly_cost_current"] = np.nan
    agg["retention_days"] = np.nan

    # IMPORTANT: keep a stable schema
    agg.to_parquet(args.features_out, index=False)
    print(f"Features rows: {len(agg)} written to {args.features_out}")

if __name__ == "__main__":
    main()
