"""Aggregate Plan A per-system pkls into a single CSV row set, then merge
into figures/stage2/stage2_summary.csv (alongside mi_greedy / gsp_qr_pivot
/ entropy_greedy / random rows that already exist).

Reads:
  figures/stage2_plan_a/*_gumbel_curve.pkl

Writes:
  figures/stage2_plan_a/stage2_summary_gumbel_aggregated.csv  (Plan A only)
  figures/stage2/stage2_summary.csv                            (merged with rest)
"""

from __future__ import annotations

import pickle
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
PA_DIR    = REPO_ROOT / "figures" / "stage2_plan_a"
OUT_CSV   = REPO_ROOT / "figures" / "stage2" / "stage2_summary.csv"


def main() -> None:
    rows = []
    for pkl in sorted(PA_DIR.glob("*_gumbel_curve.pkl")):
        with open(pkl, "rb") as f:
            d = pickle.load(f)
        meta = d["meta"]
        r = d["results"]["gumbel"]
        for ki, k in enumerate(d["k_grid"]):
            rows.append({
                "system":   meta.get("system", "?"),
                "scope":    meta.get("scope", meta.get("signal", "-")),
                "N":        meta["N"],
                "T":        meta["T"],
                "algorithm": "gumbel",
                "k":        int(k),
                "k_frac":   k / meta["N"],
                "r2_unsel": float(r["r2_unsel"][ki]),
                "r2_all":   float(r["r2_all"][ki]),
            })
    df_a = pd.DataFrame(rows)
    df_a.to_csv(PA_DIR / "stage2_summary_gumbel_aggregated.csv", index=False)
    print(f"  Plan A aggregated rows: {len(df_a)}")
    print(df_a.to_string(index=False))

    # Merge into main stage2_summary.csv: drop any pre-existing 'gumbel' rows
    # then append fresh ones.
    main_df = pd.read_csv(OUT_CSV)
    before = len(main_df)
    main_df = main_df[main_df["algorithm"] != "gumbel"]
    after_drop = len(main_df)
    merged = pd.concat([main_df, df_a], ignore_index=True)
    merged.to_csv(OUT_CSV, index=False)
    print(f"\n  main stage2_summary.csv: {before} -> {after_drop} (drop existing) "
          f"-> {len(merged)} (+{len(df_a)} Plan A rows)")


if __name__ == "__main__":
    main()
