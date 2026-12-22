"""Check WebTRIS cache progress on GPU2."""

from __future__ import annotations

import argparse
import shlex
import sys

from deploy_stage2_masked_st_transformer_unified_to_hpc import connect_client, env_secret, run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pid", default="2483215")
    parser.add_argument("--log", default="logs/webtris_l2_cache_gpu2_20260620_220526.log")
    parser.add_argument("--scale-label", default="all_active_L2")
    parser.add_argument("--window", default="20240101_20240324")
    parser.add_argument("--tail", type=int, default=120)
    parser.add_argument("--gateway-host", default="tf290q6n.zjz-service.cn")
    parser.add_argument("--gateway-port", type=int, default=23035)
    parser.add_argument("--gateway-user", default="erzhu419")
    parser.add_argument("--gateway-password-env", default="GPU2_PASSWORD")
    parser.add_argument("--remote-root", default="/home/erzhu419/sensing-compressibility-webtris")
    args = parser.parse_args()

    gpu2_password = env_secret(args.gateway_password_env)
    gateway = connect_client(args.gateway_host, args.gateway_port, args.gateway_user, gpu2_password)
    try:
        raw_dir = f"data/webtris/raw/{args.scale_label}/{args.window}"
        ckpt_dir = f"data/webtris/checkpoints/{args.scale_label}/{args.window}"
        cmd = f"""
cd {shlex.quote(args.remote_root)}
echo '---date---'
date '+%F %T %Z'
echo '---process---'
ps -p {shlex.quote(args.pid)} -o pid,ppid,stat,etime,%cpu,%mem,cmd || true
echo '---webtris_python---'
ps -eo pid,ppid,stat,etime,%cpu,%mem,cmd | grep -E '[w]ebtris_12week_cache|[p]ython' | head -n 30 || true
echo '---log_tail---'
tail -n {int(args.tail)} {shlex.quote(args.log)} 2>/dev/null || true
echo '---raw_count---'
find {shlex.quote(raw_dir)} -type f -name 'site_*.csv.gz' 2>/dev/null | wc -l
echo '---failed_count---'
if [ -f {shlex.quote(raw_dir)}/_failed_sites.csv ]; then
  tail -n +2 {shlex.quote(raw_dir)}/_failed_sites.csv | wc -l
else
  echo 0
fi
echo '---cache_files---'
ls -lh data/path_b_cache_external/*webtris_all_active_L2* 2>/dev/null || true
echo '---checkpoint_summary---'
du -sh {shlex.quote(ckpt_dir)} 2>/dev/null || true
find {shlex.quote(ckpt_dir)} -maxdepth 3 -type f 2>/dev/null | wc -l
"""
        print(run(gateway, cmd, timeout=180, check=False), flush=True)
    finally:
        gateway.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
