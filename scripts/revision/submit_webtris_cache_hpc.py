"""Submit a WebTRIS cache-building job to the HPC node via the GPU2 gateway."""

from __future__ import annotations

import argparse
import shlex
import sys

from deploy_stage2_masked_st_transformer_unified_to_hpc import connect_client, env_secret, run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale", choices=("L0", "L1", "L2"), required=True)
    parser.add_argument("--start", default="2024-01-01")
    parser.add_argument("--weeks", type=int, default=12)
    parser.add_argument("--min-completeness", type=float, default=0.7)
    parser.add_argument("--n-jobs", type=int, default=16)
    parser.add_argument("--download-jobs", type=int, default=1)
    parser.add_argument("--download-batch-size", type=int, default=64)
    parser.add_argument("--page-size", type=int, default=7)
    parser.add_argument("--sleep", type=float, default=0.02)
    parser.add_argument("--refresh-sites", action="store_true")
    parser.add_argument("--refresh-reports", action="store_true")
    parser.add_argument("--insecure-ssl", action="store_true")
    parser.add_argument("--gateway-host", default="tf290q6n.zjz-service.cn")
    parser.add_argument("--gateway-port", type=int, default=23035)
    parser.add_argument("--gateway-user", default="erzhu419")
    parser.add_argument("--gateway-password-env", default="GPU2_PASSWORD")
    parser.add_argument("--hpc-host", default="202.197.46.16")
    parser.add_argument("--hpc-port", type=int, default=22)
    parser.add_argument("--hpc-user", default="zhengliang01")
    parser.add_argument("--hpc-password-env", default="HPC_PASSWORD")
    parser.add_argument("--remote-root", default="/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris")
    parser.add_argument("--python-bin", default="/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
    parser.add_argument("--partition", default="gpu")
    parser.add_argument("--node", default="node007")
    parser.add_argument("--gres", default="gpu:1")
    parser.add_argument("--cpus-per-task", type=int, default=24)
    parser.add_argument("--time", default="24:00:00")
    parser.add_argument("--job-name", default=None)
    parser.add_argument("--submit", action="store_true")
    args = parser.parse_args()

    job_name = args.job_name or f"scomp_webtris_{args.scale.lower()}_cache"
    cache_cmd = [
        shlex.quote(args.python_bin),
        "scripts/revision/webtris_12week_cache.py",
        "--scale",
        shlex.quote(args.scale),
        "--start",
        shlex.quote(args.start),
        "--weeks",
        str(args.weeks),
        "--min-completeness",
        str(args.min_completeness),
        "--n-jobs",
        str(args.n_jobs),
        "--download-jobs",
        str(args.download_jobs),
        "--download-batch-size",
        str(args.download_batch_size),
        "--page-size",
        str(args.page_size),
        "--sleep",
        str(args.sleep),
    ]
    if args.refresh_sites:
        cache_cmd.append("--refresh-sites")
    if args.refresh_reports:
        cache_cmd.append("--refresh-reports")
    if args.insecure_ssl:
        cache_cmd.append("--insecure-ssl")
    launch = (
        "set -euo pipefail; "
        "export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1; "
        f"cd {shlex.quote(args.remote_root)}; "
        + " ".join(cache_cmd)
    )

    gpu2_password = env_secret(args.gateway_password_env)
    hpc_password = env_secret(args.hpc_password_env)
    gateway = connect_client(args.gateway_host, args.gateway_port, args.gateway_user, gpu2_password)
    try:
        hpc_sock = gateway.get_transport().open_channel(
            "direct-tcpip",
            (args.hpc_host, args.hpc_port),
            ("127.0.0.1", 0),
        )
        hpc = connect_client(args.hpc_host, args.hpc_port, args.hpc_user, hpc_password, sock=hpc_sock)
        try:
            remote_root = run(
                hpc,
                f"mkdir -p {shlex.quote(args.remote_root)}/logs && cd {shlex.quote(args.remote_root)} && pwd",
                check=True,
            ).strip().splitlines()[-1]
            print(f"remote_root={remote_root}", flush=True)
            print(run(hpc, "hostname; whoami; date '+%F %T %Z'", check=False), flush=True)
            print("launch:", launch, flush=True)
            if not args.submit:
                print("dry-run only; pass --submit to enqueue", flush=True)
                return 0

            cmd = f"""
cd {shlex.quote(remote_root)}
running=$(squeue -h -u "$USER" -n {shlex.quote(job_name)} -o '%A %T %M %R' || true)
if [ -n "$running" ]; then
  echo "already queued/running:"
  echo "$running"
  exit 0
fi
sbatch -p {shlex.quote(args.partition)} -N1 -w {shlex.quote(args.node)} --gres={shlex.quote(args.gres)} --cpus-per-task={int(args.cpus_per_task)} --time={shlex.quote(args.time)} --job-name={shlex.quote(job_name)} --output={shlex.quote(remote_root)}/logs/slurm_{job_name}_%j.out --chdir={shlex.quote(remote_root)} --wrap {shlex.quote(launch)}
squeue -u "$USER" -n {shlex.quote(job_name)} -o '%A %P %j %u %T %M %D %R'
"""
            print(run(hpc, cmd, timeout=120, check=False), flush=True)
        finally:
            hpc.close()
    finally:
        gateway.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
