"""Upload the SimBench power branch pipeline to the GPU2 workspace.

This is the GPU2-side companion of ``upload_unified_pipeline_to_hpc.py``.  It
only transfers source/configuration files and never uploads large caches or
experiment outputs.
"""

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


PIPELINE_FILES = [
    "configs/fullscale_systems_registry.csv",
    "docs/fullscale_unified_stage1_to_stage2_pipeline.md",
    "docs/simbench_power_execution_log.md",
    "scripts/revision/simbench_power_cache.py",
    "scripts/revision/run_simbench_power_pipeline.py",
    "scripts/revision/webtris_12week_cache.py",
    "scripts/revision/stage1_fullscale_sweep.py",
    "scripts/revision/stage1_l5_ablation.py",
    "scripts/revision/stage2_masked_st_transformer.py",
    "scripts/revision/stage2_metric_distribution_audit.py",
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway-host", default="tf290q6n.zjz-service.cn")
    parser.add_argument("--gateway-port", type=int, default=23035)
    parser.add_argument("--gateway-user", default="erzhu419")
    parser.add_argument("--gateway-password-env", default="GPU2_PASSWORD")
    parser.add_argument("--remote-root", default="/home/erzhu419/sensing-compressibility-webtris")
    parser.add_argument("--python-bin", default="/home/erzhu419/scomp-simbench-py312/bin/python")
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

        sftp = gateway.open_sftp()
        try:
            uploaded, skipped = upload_tree(sftp, REPO_ROOT, remote_root, "sensingcompress")
            print(f"uploaded sensingcompress files={uploaded} skipped={skipped}", flush=True)
            for rel in PIPELINE_FILES:
                changed = upload_file(sftp, REPO_ROOT, remote_root, rel, force=True)
                print(f"upload {'changed' if changed else 'same'} {rel}", flush=True)
        finally:
            sftp.close()

        py = shlex.quote(args.python_bin)
        compile_cmd = (
            f"cd {shlex.quote(remote_root)} && "
            f"{py} -m py_compile "
            "scripts/revision/simbench_power_cache.py "
            "scripts/revision/run_simbench_power_pipeline.py "
            "scripts/revision/webtris_12week_cache.py"
        )
        print(run(gateway, compile_cmd, timeout=180, check=True), flush=True)
    finally:
        gateway.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
