import argparse
import json
import os
import sys
from datetime import datetime, timezone
import requests
import pandas as pd

AZURE_IMDS_TOKEN_URL = "http://169.254.169.254/metadata/identity/oauth2/token"
LOG_ANALYTICS_QUERY_URL = "https://api.loganalytics.io/v1/workspaces/{workspace_id}/query"

def get_mi_token(resource: str = "https://api.loganalytics.io/") -> str:
    """
    Gets an access token using Managed Identity (works on AML compute if MI enabled).
    """
    params = {"api-version": "2018-02-01", "resource": resource}
    headers = {"Metadata": "true"}
    r = requests.get(AZURE_IMDS_TOKEN_URL, params=params, headers=headers, timeout=20)
    r.raise_for_status()
    return r.json()["access_token"]

def run_kql(workspace_id: str, kql: str, token: str, timespan: str | None = None) -> pd.DataFrame:
    url = LOG_ANALYTICS_QUERY_URL.format(workspace_id=workspace_id)
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    payload = {"query": kql}
    if timespan:
        payload["timespan"] = timespan  # e.g. "2025-12-01T00:00:00Z/2025-12-31T00:00:00Z"
    r = requests.post(url, headers=headers, data=json.dumps(payload), timeout=60)
    r.raise_for_status()
    data = r.json()

    if "tables" not in data or len(data["tables"]) == 0:
        return pd.DataFrame()

    table = data["tables"][0]
    cols = [c["name"] for c in table["columns"]]
    rows = table["rows"]
    return pd.DataFrame(rows, columns=cols)

def load_kql_file(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()

def ensure_utc_iso(s: str) -> str:
    # Accept ISO input, ensure Z suffix.
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--la-workspace-id", required=True)
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--jobs-out", required=True)
    ap.add_argument("--activity-out", required=True)
    args = ap.parse_args()

    start = ensure_utc_iso(args.start)
    end = ensure_utc_iso(args.end)
    timespan = f"{start}/{end}"

    token = get_mi_token()

    jobs_kql = load_kql_file("kql_jobs.kql")
    activity_kql = load_kql_file("kql_activity.kql")

    df_jobs = run_kql(args.la_workspace_id, jobs_kql, token, timespan=timespan)
    df_activity = run_kql(args.la_workspace_id, activity_kql, token, timespan=timespan)

    # Write parquet for downstream steps
    os.makedirs(os.path.dirname(args.jobs_out), exist_ok=True)
    os.makedirs(os.path.dirname(args.activity_out), exist_ok=True)

    df_jobs.to_parquet(args.jobs_out, index=False)
    df_activity.to_parquet(args.activity_out, index=False)

    print(f"Wrote jobs rows: {len(df_jobs)} to {args.jobs_out}")
    print(f"Wrote activity rows: {len(df_activity)} to {args.activity_out}")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"FAILED: {e}", file=sys.stderr)
        raise
