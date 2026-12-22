"""Read-only audit of WebTRIS files on the HPC node via the GPU2 gateway."""

from __future__ import annotations

import argparse
import os
import shlex
import sys

from deploy_stage2_masked_st_transformer_unified_to_hpc import connect_client, env_secret, run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale-id", default="webtris_major_motorways_L1")
    parser.add_argument("--gateway-host", default="tf290q6n.zjz-service.cn")
    parser.add_argument("--gateway-port", type=int, default=23035)
    parser.add_argument("--gateway-user", default="erzhu419")
    parser.add_argument("--gateway-password-env", default="GPU2_PASSWORD")
    parser.add_argument("--hpc-host", default="202.197.46.16")
    parser.add_argument("--hpc-port", type=int, default=22)
    parser.add_argument("--hpc-user", default="zhengliang01")
    parser.add_argument("--hpc-password-env", default="HPC_PASSWORD")
    parser.add_argument(
        "--remote-root",
        action="append",
        default=[
            "/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris-l1",
            "/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris",
        ],
    )
    args = parser.parse_args()

    gpu2_password = env_secret(args.gateway_password_env)
    hpc_password = env_secret(args.hpc_password_env)
    gateway = connect_client(args.gateway_host, args.gateway_port, args.gateway_user, gpu2_password)
    try:
        sock = gateway.get_transport().open_channel(
            "direct-tcpip",
            (args.hpc_host, args.hpc_port),
            ("127.0.0.1", 0),
        )
        hpc = connect_client(args.hpc_host, args.hpc_port, args.hpc_user, hpc_password, sock=sock)
        try:
            roots = " ".join(shlex.quote(r) for r in args.remote_root)
            scale = shlex.quote(args.scale_id)
            cmd = f"""
set -u
echo "LOGIN $(hostname) $(whoami) $(date '+%F %T %Z')"
for root in {roots}; do
  echo "===== ROOT $root ====="
  if [ ! -d "$root" ]; then
    echo "MISSING_ROOT"
    continue
  fi
  cd "$root" || continue
  echo "-- core files"
  for f in \\
    data/path_b_cache_external/webtris_major_motorways_L1_20240101_20240324.pkl \\
    data/path_b_cache_external/webtris_m25_L0_20240101_20240324.pkl \\
    data/path_b_cache_external/webtris_all_active_L2_20240101_20240324.pkl \\
    configs/fullscale_systems_registry.csv \\
    figures/revision/stage1_l5_ablation/stage1_l5_ablation_best_summary.csv \\
    figures/revision/stage1_l5_ablation/stage1_l5_ablation_all_configs.csv \\
    scripts/revision/stage2_masked_st_transformer.py \\
    scripts/revision/stage2_metric_distribution_audit.py \\
    scripts/revision/launch_stage2_masked_st_transformer_webtris_l1_node007.sh \\
    scripts/revision/launch_stage2_masked_st_transformer_webtris_node007.sh; do
    if [ -e "$f" ]; then
      stat -c "%n %s %y" "$f"
    else
      echo "MISSING $f"
    fi
  done
  echo "-- selected registry rows"
  python - <<'PY' 2>/dev/null || true
import csv
from pathlib import Path
p = Path("configs/fullscale_systems_registry.csv")
if p.exists():
    for r in csv.DictReader(p.open(newline="", encoding="utf-8-sig")):
        if str(r.get("scale_id", "")).startswith("webtris"):
            print(r.get("scale_id"), r.get("cache_status"), r.get("cache_path"), r.get("T"), r.get("N"))
PY
  echo "-- stage1 l5 rows"
  python - <<PY 2>/dev/null || true
import pandas as pd
from pathlib import Path
scale = {args.scale_id!r}
p = Path("figures/revision/stage1_l5_ablation/stage1_l5_ablation_best_summary.csv")
if p.exists():
    df = pd.read_csv(p)
    cols = ["scale_id","epsilon","best_subset","best_omega","best_rho","best_k_star"]
    print(df[df.scale_id == scale][cols].to_string(index=False))
PY
  echo "-- selection checkpoints"
  find figures/revision/stage2_stage1_guided/selection_checkpoints -maxdepth 1 -type f -name '*{args.scale_id}*' -printf '%f %s %TY-%Tm-%Td %TH:%TM\\n' 2>/dev/null | sort || true
  echo "-- stage2 result csvs"
  find figures/revision/stage2_masked_st_transformer -maxdepth 2 -type f \\( -name '*webtris*l1*.csv' -o -name '*webtris*L1*.csv' -o -name '*webtris_l1*.csv' \\) -printf '%p %s %TY-%Tm-%Td %TH:%TM\\n' 2>/dev/null | sort || true
  echo "-- model checkpoints count"
  find figures/revision/stage2_masked_st_transformer/model_checkpoints -type f -name '*{args.scale_id}*.pt' 2>/dev/null | wc -l
  find figures/revision/stage2_masked_st_transformer/model_checkpoints -type f -name '*{args.scale_id}*.pt' -printf '%f %s %TY-%Tm-%Td %TH:%TM\\n' 2>/dev/null | sort | head -20
  echo "-- queue"
  squeue -u "$USER" -o '%A %P %j %T %M %D %R' 2>/dev/null | head -20 || true
done
"""
            print(run(hpc, cmd, timeout=180, check=False), flush=True)
        finally:
            hpc.close()
    finally:
        gateway.close()


if __name__ == "__main__":
    sys.exit(main())
