"""Backup WebTRIS L2 minc0.9 outputs on GPU2 and restart minc0.7 cache build."""

from __future__ import annotations

import argparse
import shlex
import sys

from deploy_stage2_masked_st_transformer_unified_to_hpc import (
    REPO_ROOT,
    connect_client,
    env_secret,
    run,
    upload_file,
    upload_tree,
)


SMALL_FILES = [
    "configs/fullscale_systems_registry.csv",
    "docs/webtris_12week_execution_log.md",
    "scripts/revision/webtris_12week_cache.py",
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway-host", default="tf290q6n.zjz-service.cn")
    parser.add_argument("--gateway-port", type=int, default=23035)
    parser.add_argument("--gateway-user", default="erzhu419")
    parser.add_argument("--gateway-password-env", default="GPU2_PASSWORD")
    parser.add_argument("--remote-root", default="/home/erzhu419/sensing-compressibility-webtris")
    parser.add_argument("--python-bin", default="/home/erzhu419/resac_envs/resac-jax-535-py310-final/bin/python")
    parser.add_argument("--upload", action="store_true")
    parser.add_argument("--start", action="store_true")
    parser.add_argument("--n-jobs", type=int, default=16)
    parser.add_argument("--download-jobs", type=int, default=16)
    parser.add_argument("--download-batch-size", type=int, default=64)
    parser.add_argument("--page-size", type=int, default=10000)
    parser.add_argument("--sleep", type=float, default=0.02)
    args = parser.parse_args()

    gpu2_password = env_secret(args.gateway_password_env)
    gateway = connect_client(args.gateway_host, args.gateway_port, args.gateway_user, gpu2_password)
    try:
        remote_root = run(
            gateway,
            f"mkdir -p {shlex.quote(args.remote_root)} && cd {shlex.quote(args.remote_root)} && pwd",
            check=True,
        ).strip().splitlines()[-1]
        print(f"remote_root={remote_root}", flush=True)
        print(run(gateway, "hostname; whoami; date '+%F %T %Z'", check=False), flush=True)

        if args.upload:
            sftp = gateway.open_sftp()
            try:
                uploaded, skipped = upload_tree(sftp, REPO_ROOT, remote_root, "sensingcompress")
                print(f"uploaded sensingcompress files={uploaded} skipped={skipped}", flush=True)
                for rel in SMALL_FILES:
                    changed = upload_file(sftp, REPO_ROOT, remote_root, rel, force=True)
                    print(f"upload small {'changed' if changed else 'same'} {rel}", flush=True)
            finally:
                sftp.close()
            print(
                run(
                    gateway,
                    f"cd {shlex.quote(remote_root)} && {shlex.quote(args.python_bin)} -m py_compile scripts/revision/webtris_12week_cache.py",
                    timeout=120,
                    check=True,
                ),
                flush=True,
            )

        backup_cmd = f"""
set -e
cd {shlex.quote(remote_root)}
echo '---before---'
ls -lh data/path_b_cache_external/webtris_all_active_L2_20240101_20240324.pkl 2>/dev/null || true
du -sh data/webtris/checkpoints/all_active_L2/20240101_20240324 2>/dev/null || true
echo '---running---'
ps -eo pid=,comm=,args= | awk '$2 ~ /^python/ && index($0, "webtris_12week_cache.py --scale L2") {{print}}'
mkdir -p data/path_b_cache_external/minc0p9_backup data/webtris/checkpoints/minc0p9_backup
if [ -f data/path_b_cache_external/webtris_all_active_L2_20240101_20240324.pkl ]; then
  cp -n data/path_b_cache_external/webtris_all_active_L2_20240101_20240324.pkl data/path_b_cache_external/minc0p9_backup/webtris_all_active_L2_20240101_20240324_minc0p9.pkl
fi
if [ -d data/webtris/checkpoints/all_active_L2/20240101_20240324 ]; then
  rm -rf data/webtris/checkpoints/minc0p9_backup/all_active_L2_20240101_20240324_minc0p9
  mv data/webtris/checkpoints/all_active_L2/20240101_20240324 data/webtris/checkpoints/minc0p9_backup/all_active_L2_20240101_20240324_minc0p9
fi
rm -f data/path_b_cache_external/webtris_all_active_L2_20240101_20240324.pkl
echo '---backup_cache---'
ls -lh data/path_b_cache_external/minc0p9_backup/ 2>/dev/null || true
echo '---backup_ckpt---'
du -sh data/webtris/checkpoints/minc0p9_backup/all_active_L2_20240101_20240324_minc0p9 2>/dev/null || true
echo '---raw_count---'
find data/webtris/raw/all_active_L2/20240101_20240324 -type f -name 'site_*.csv.gz' 2>/dev/null | wc -l
"""
        print(run(gateway, backup_cmd, timeout=600, check=False), flush=True)

        launch = (
            "set -euo pipefail; "
            "export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1; "
            f"cd {shlex.quote(remote_root)}; "
            f"{shlex.quote(args.python_bin)} scripts/revision/webtris_12week_cache.py "
            "--scale L2 --start 2024-01-01 --weeks 12 --min-completeness 0.7 "
            f"--n-jobs {int(args.n_jobs)} "
            f"--download-jobs {int(args.download_jobs)} "
            f"--download-batch-size {int(args.download_batch_size)} "
            f"--page-size {int(args.page_size)} "
            f"--sleep {float(args.sleep)} "
            "--insecure-ssl"
        )
        print("launch:", launch, flush=True)
        if not args.start:
            print("dry-run after backup; pass --start to launch minc0.7 rebuild", flush=True)
            return 0
        start_cmd = f"""
cd {shlex.quote(remote_root)}
mkdir -p logs
running=$(ps -eo pid=,comm=,args= | awk '$2 ~ /^python/ && index($0, "webtris_12week_cache.py --scale L2") {{print}}')
if [ -n "$running" ]; then
  echo 'already running:'
  echo "$running"
  exit 0
fi
log=logs/webtris_l2_cache_minc0p7_gpu2_$(date +%Y%m%d_%H%M%S).log
nohup bash -lc {shlex.quote(launch)} > "$log" 2>&1 &
pid=$!
echo "PID=$pid"
echo "LOG=$log"
sleep 2
ps -p "$pid" -o pid,ppid,stat,etime,cmd || true
tail -n 60 "$log" || true
"""
        print(run(gateway, start_cmd, timeout=180, check=False), flush=True)
    finally:
        gateway.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
