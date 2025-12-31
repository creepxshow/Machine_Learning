import argparse
import pandas as pd
import numpy as np

# Redundancy classes (extend with GZRS if you want)
LEVELS = ["LRS", "ZRS", "GRS"]

def min_required(environment: str, workload_type: str) -> str:
    env = (environment or "").lower()
    wt = (workload_type or "").lower()

    # Your baseline rules (edit as needed)
    if env == "production" and wt in ["database", "db"]:
        return "GRS"
    if env in ["staging", "test"]:
        return "ZRS"
    if env == "development":
        return "LRS"
    return "ZRS"  # conservative default

def level_rank(level: str) -> int:
    return LEVELS.index(level)

def choose_optimal(row) -> str:
    req = min_required(row.get("environment", "unknown"), row.get("workload_type", "unknown"))

    # If you have cost estimates per redundancy, pick cheapest that meets req.
    # Placeholder logic: without cost, just use req.
    # Replace with:
    # costs = {"LRS": row["cost_lrs"], "ZRS": row["cost_zrs"], "GRS": row["cost_grs"]}
    # eligible = {k:v for k,v in costs.items() if level_rank(k) >= level_rank(req)}
    # return min(eligible, key=eligible.get)

    return req

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--features-in", required=True)
    ap.add_argument("--labeled-out", required=True)
    args = ap.parse_args()

    df = pd.read_parquet(args.features_in)

    df["optimal_redundancy_class"] = df.apply(choose_optimal, axis=1)

    # Basic sanity
    df = df[df["optimal_redundancy_class"].isin(LEVELS)].copy()
    df.to_parquet(args.labeled_out, index=False)
    print(f"Labeled rows: {len(df)} written to {args.labeled_out}")

if __name__ == "__main__":
    main()
