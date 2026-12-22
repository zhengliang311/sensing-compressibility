"""Check WebTRIS HPC jobs and recent logs via the GPU2 gateway."""

from __future__ import annotations

import argparse
import shlex
import sys

from deploy_stage2_masked_st_transformer_unified_to_hpc import connect_client, env_secret, run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job-name", default="scomp_webtris_l2_cache")
    parser.add_argument("--job-ids", default="")
    parser.add_argument("--tail", type=int, default=80)
    parser.add_argument("--gateway-host", default="tf290q6n.zjz-service.cn")
    parser.add_argument("--gateway-port", type=int, default=23035)
    parser.add_argument("--gateway-user", default="erzhu419")
    parser.add_argument("--gateway-password-env", default="GPU2_PASSWORD")
    parser.add_argument("--hpc-host", default="202.197.46.16")
    parser.add_argument("--hpc-port", type=int, default=22)
    parser.add_argument("--hpc-user", default="zhengliang01")
    parser.add_argument("--hpc-password-env", default="HPC_PASSWORD")
    parser.add_argument("--remote-root", default="/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris")
    args = parser.parse_args()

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
            job_filter = shlex.quote(args.job_name)
            id_filter = shlex.quote(args.job_ids) if args.job_ids else ""
            cmd = f"""
cd {shlex.quote(args.remote_root)}
echo '## date'
date '+%F %T %Z'
echo '## squeue webtris'
squeue -u "$USER" -o '%A %P %.40j %T %M %D %R' | grep -E 'JOBID|webtris|scomp' || true
if [ -n {id_filter!r} ]; then
  echo '## sacct requested jobs'
  sacct -j {id_filter} --format=JobID,JobName%40,State,Elapsed,ExitCode,NodeList%20 -P || true
fi
echo '## matching logs'
ls -lh logs/slurm_{job_filter}_*.out 2>/dev/null | tail -n 10 || true
latest=$(ls -t logs/slurm_{job_filter}_*.out 2>/dev/null | head -n 1 || true)
if [ -n "$latest" ]; then
  echo "## tail $latest"
  tail -n {int(args.tail)} "$latest"
fi
"""
            print(run(hpc, cmd, timeout=120, check=False), flush=True)
        finally:
            hpc.close()
    finally:
        gateway.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
