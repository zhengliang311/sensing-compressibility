"""Deploy and optionally launch EEA hourly PM2.5 cache construction on GPU2."""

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
    "docs/fullscale_unified_stage1_to_stage2_pipeline.md",
    "docs/eea_pm25_execution_log.md",
    "scripts/revision/webtris_12week_cache.py",
    "scripts/revision/eea_pm25_hourly_cache.py",
    "scripts/revision/run_eea_hourly_pipeline.py",
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale", choices=("L0", "L1", "L2"), required=True)
    parser.add_argument("--years", default="2018-2024")
    parser.add_argument("--station-aggregation", choices=("station_mean", "best_sampling"), default="station_mean")
    parser.add_argument("--min-completeness", type=float, default=0.50)
    parser.add_argument("--max-gap-hours", type=int, default=24 * 30)
    parser.add_argument("--sensitivity-thresholds", default="0.70,0.50,0.20")
    parser.add_argument("--profile-only", action="store_true")
    parser.add_argument("--dependence-max-rows", type=int, default=20000)
    parser.add_argument("--n-jobs", type=int, default=16)
    parser.add_argument("--download-jobs", type=int, default=4)
    parser.add_argument("--max-rawdata-links", type=int, default=None)
    parser.add_argument("--max-sites", type=int, default=None)
    parser.add_argument("--skip-query", action="store_true")
    parser.add_argument("--no-download", action="store_true")
    parser.add_argument("--refresh-downloads", action="store_true")
    parser.add_argument("--refresh-series", action="store_true")
    parser.add_argument("--insecure-ssl", action="store_true")
    parser.add_argument("--gateway-host", default="tf290q6n.zjz-service.cn")
    parser.add_argument("--gateway-port", type=int, default=23035)
    parser.add_argument("--gateway-user", default="erzhu419")
    parser.add_argument("--gateway-password-env", default="GPU2_PASSWORD")
    parser.add_argument("--remote-root", default="/home/erzhu419/sensing-compressibility-webtris")
    parser.add_argument("--python-bin", default="/home/erzhu419/resac_envs/resac-jax-535-py310-final/bin/python")
    parser.add_argument("--skip-upload", action="store_true")
    parser.add_argument("--submit", action="store_true")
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
        print(run(gateway, "hostname; whoami; date '+%F %T %Z'; df -h .", check=False), flush=True)

        if not args.skip_upload:
            sftp = gateway.open_sftp()
            try:
                uploaded, skipped = upload_tree(sftp, REPO_ROOT, remote_root, "sensingcompress")
                print(f"uploaded sensingcompress files={uploaded} skipped={skipped}", flush=True)
                for rel in SMALL_FILES:
                    changed = upload_file(sftp, REPO_ROOT, remote_root, rel, force=True)
                    print(f"upload small {'changed' if changed else 'same'} {rel}", flush=True)
            finally:
                sftp.close()
        else:
            print("skip upload: reusing remote files", flush=True)

        compile_cmd = (
            f"cd {shlex.quote(remote_root)} && "
            f"{shlex.quote(args.python_bin)} -m py_compile "
            "scripts/revision/eea_pm25_hourly_cache.py "
            "scripts/revision/run_eea_hourly_pipeline.py "
            "scripts/revision/webtris_12week_cache.py"
        )
        print(run(gateway, compile_cmd, timeout=120, check=True), flush=True)

        cache_cmd = [
            shlex.quote(args.python_bin),
            "scripts/revision/eea_pm25_hourly_cache.py",
            "--scale", shlex.quote(args.scale),
            "--years", shlex.quote(args.years),
            "--station-aggregation", shlex.quote(args.station_aggregation),
            "--min-completeness", str(args.min_completeness),
            "--max-gap-hours", str(args.max_gap_hours),
            "--sensitivity-thresholds", shlex.quote(args.sensitivity_thresholds),
            "--dependence-max-rows", str(args.dependence_max_rows),
            "--n-jobs", str(args.n_jobs),
            "--download-jobs", str(args.download_jobs),
            "--update-registry",
        ]
        if args.max_rawdata_links is not None:
            cache_cmd.extend(["--max-rawdata-links", str(args.max_rawdata_links)])
        if args.max_sites is not None:
            cache_cmd.extend(["--max-sites", str(args.max_sites)])
        if args.skip_query:
            cache_cmd.append("--skip-query")
        if args.no_download:
            cache_cmd.append("--no-download")
        if args.refresh_downloads:
            cache_cmd.append("--refresh-downloads")
        if args.refresh_series:
            cache_cmd.append("--refresh-series")
        if args.insecure_ssl:
            cache_cmd.append("--insecure-ssl")
        if args.profile_only:
            cache_cmd.append("--profile-only")

        launch = (
            "set -euo pipefail; "
            "export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1; "
            f"cd {shlex.quote(remote_root)}; "
            + " ".join(cache_cmd)
        )
        print("launch:", launch, flush=True)
        if not args.submit:
            print("dry-run only; pass --submit to start", flush=True)
            return 0

        cmd = f"""
cd {shlex.quote(remote_root)}
mkdir -p logs
running=$(ps -eo pid=,comm=,args= | awk '$2 ~ /^python/ && index($0, "eea_pm25_hourly_cache.py --scale {args.scale}") {{print}}')
if [ -n "$running" ]; then
  echo 'already running:'
  echo "$running"
  exit 0
fi
log=logs/eea_hourly_pm25_{args.scale.lower()}_cache_gpu2_$(date +%Y%m%d_%H%M%S).log
nohup bash -lc {shlex.quote(launch)} > "$log" 2>&1 &
pid=$!
echo "PID=$pid"
echo "LOG=$log"
sleep 2
ps -p "$pid" -o pid,ppid,stat,etime,cmd || true
tail -n 60 "$log" || true
"""
        print(run(gateway, cmd, timeout=180, check=False), flush=True)
    finally:
        gateway.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
