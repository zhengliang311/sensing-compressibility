"""Deploy and optionally launch WebTRIS L1 masked-ST-transformer jobs on node007.

This is intentionally separate from the nine-scale unified launcher so the
parallel Europe candidate experiment does not get mixed into the main result
refresh.
"""

from __future__ import annotations

import argparse
import csv
import shlex
import sys
from pathlib import Path

from deploy_stage2_masked_st_transformer_unified_to_hpc import (
    REPO_ROOT,
    connect_client,
    env_secret,
    remote_path,
    run,
    run_srun,
    upload_compatible_pickle_cache,
    upload_file,
    upload_tree,
)


SCALE_ID = "webtris_major_motorways_L1"
CACHE_REL = "data/path_b_cache_external/webtris_major_motorways_L1_20240101_20240324.pkl"

SMALL_FILES = [
    "configs/fullscale_systems_registry.csv",
    "figures/revision/stage1_l5_ablation/stage1_l5_ablation_best_summary.csv",
    "figures/revision/stage1_l5_ablation/stage1_l5_ablation_all_configs.csv",
    "scripts/revision/stage1_fullscale_sweep.py",
    "scripts/revision/stage1_l5_ablation.py",
    "scripts/revision/stage2_temporal_split.py",
    "scripts/revision/stage2_stage1_guided.py",
    "scripts/revision/stage2_graph_regularized_reconstruction.py",
    "scripts/revision/stage2_masked_st_transformer.py",
    "scripts/revision/launch_stage2_masked_st_transformer_webtris_l1_node007.sh",
]


def upload_selection_checkpoints(sftp, remote_root: str) -> int:
    count = 0
    local_dir = REPO_ROOT / "figures" / "revision" / "stage2_stage1_guided" / "selection_checkpoints"
    if not local_dir.exists():
        return 0
    for local in sorted(local_dir.glob("*webtris_major_motorways_L1*.npz")):
        rel = local.relative_to(REPO_ROOT).as_posix()
        upload_file(sftp, REPO_ROOT, remote_root, rel, force=True)
        count += 1
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description="Deploy WebTRIS L1 masked-ST-transformer jobs to HPC node007.")
    parser.add_argument("--gateway-host", default="tf290q6n.zjz-service.cn")
    parser.add_argument("--gateway-port", type=int, default=23035)
    parser.add_argument("--gateway-user", default="erzhu419")
    parser.add_argument("--gateway-password-env", default="GPU2_PASSWORD")
    parser.add_argument("--hpc-host", default="202.197.46.16")
    parser.add_argument("--hpc-port", type=int, default=22)
    parser.add_argument("--hpc-user", default="zhengliang01")
    parser.add_argument("--hpc-password-env", default="HPC_PASSWORD")
    parser.add_argument("--partition", default="gpu")
    parser.add_argument("--node", default="node007")
    parser.add_argument("--audit-gres", default="gpu:1")
    parser.add_argument("--job-gres", default="gpu:3")
    parser.add_argument("--cpus-per-task", type=int, default=24)
    parser.add_argument("--job-name", default="scomp_webtris_l1")
    parser.add_argument("--remote-root", default="/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris-l1")
    parser.add_argument("--python-bin", default="/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
    parser.add_argument("--seeds", default="0-2")
    parser.add_argument("--cuda-devices", default="0,1,2")
    parser.add_argument("--parallel-jobs", default="3")
    parser.add_argument("--audit-only", action="store_true")
    parser.add_argument(
        "--skip-upload",
        action="store_true",
        help="Reuse files already present on the remote root; still run the remote audit before optional launch.",
    )
    parser.add_argument("--start", action="store_true")
    args = parser.parse_args()

    gpu2_password = env_secret(args.gateway_password_env)
    hpc_password = env_secret(args.hpc_password_env)

    print(f"local root: {REPO_ROOT}", flush=True)
    print(f"cache: {CACHE_REL} size={(REPO_ROOT / CACHE_REL).stat().st_size}", flush=True)

    gateway = connect_client(args.gateway_host, args.gateway_port, args.gateway_user, gpu2_password)
    try:
        print("gateway:", run(gateway, "hostname; whoami; date '+%F %T %Z'", check=False), flush=True)
        hpc_sock = gateway.get_transport().open_channel(
            "direct-tcpip",
            (args.hpc_host, args.hpc_port),
            ("127.0.0.1", 0),
        )
        hpc = connect_client(args.hpc_host, args.hpc_port, args.hpc_user, hpc_password, sock=hpc_sock)
        try:
            print("hpc login:", run(hpc, "hostname; whoami; pwd; date '+%F %T %Z'", check=False), flush=True)
            remote_root = run(
                hpc,
                f"mkdir -p {shlex.quote(args.remote_root)} && cd {shlex.quote(args.remote_root)} && pwd",
                check=True,
            ).strip().splitlines()[-1]
            print(f"remote_root={remote_root}", flush=True)

            print(run_srun(
                hpc,
                partition=args.partition,
                node=args.node,
                gres=args.audit_gres,
                time_limit="00:05:00",
                script="hostname; whoami; nvidia-smi --query-gpu=index,name,memory.used,memory.total,utilization.gpu --format=csv,noheader,nounits || true; df -h .",
                check=False,
            ), flush=True)

            if not args.audit_only and not args.skip_upload:
                sftp = hpc.open_sftp()
                try:
                    uploaded, skipped = upload_tree(sftp, REPO_ROOT, remote_root, "sensingcompress")
                    print(f"uploaded sensingcompress files={uploaded} skipped={skipped}", flush=True)
                    for rel in SMALL_FILES:
                        chmod = 0o755 if rel.endswith(".sh") else None
                        changed = upload_file(sftp, REPO_ROOT, remote_root, rel, force=True, chmod=chmod)
                        print(f"upload small {'changed' if changed else 'same'} {rel}", flush=True)
                    cache_changed = upload_compatible_pickle_cache(sftp, REPO_ROOT, remote_root, CACHE_REL)
                    print(f"upload cache {'changed/missing' if cache_changed else 'same-size'} {CACHE_REL}", flush=True)
                    ckpt_count = upload_selection_checkpoints(sftp, remote_root)
                    print(f"uploaded WebTRIS selection checkpoints={ckpt_count}", flush=True)
                finally:
                    sftp.close()
            elif args.skip_upload:
                print("skip upload: reusing remote files already present under remote_root", flush=True)

            audit_cmd = f"""
cd {shlex.quote(remote_root)}
{shlex.quote(args.python_bin)} - <<'PY'
import csv, pathlib, pickle, sys, numpy as np, pandas as pd, torch
root = pathlib.Path('.').resolve()
sys.path.insert(0, str(root / 'scripts' / 'revision'))
import stage2_temporal_split as s2
import stage2_graph_regularized_reconstruction as gr
reg = {{r['scale_id']: r for r in csv.DictReader(open(root/'configs/fullscale_systems_registry.csv', newline='', encoding='utf-8-sig'))}}
rel = reg['{SCALE_ID}']['cache_path']
p = root / rel
print('REMOTE_ROOT', root)
print('CACHE', rel, p.exists(), p.stat().st_size if p.exists() else -1)
cache = s2.load_cache(p)
X = np.asarray(cache['X_raw'] if 'X_raw' in cache else cache['X'])
print('X', X.shape, bool(np.isfinite(X).all()))
summary = pd.read_csv(root/'figures/revision/stage1_l5_ablation/stage1_l5_ablation_best_summary.csv')
print(summary[summary.scale_id == '{SCALE_ID}'][['epsilon','best_subset','best_omega','best_rho','best_k_star']].to_string(index=False))
dates = pd.DatetimeIndex(cache['dates'])
split = gr.split_threeway('{SCALE_ID}', dates, len(dates))
print('SPLIT', split.mode, split.spec, len(split.train), len(split.val), len(split.test))
print('TORCH', torch.__version__, torch.cuda.is_available(), torch.cuda.device_count())
for rel in {SMALL_FILES!r}:
    q = root / rel
    print('FILE', rel, q.exists(), q.stat().st_size if q.exists() else -1)
print('REMOTE_AUDIT_OK')
PY
"""
            print(run_srun(
                hpc,
                partition=args.partition,
                node=args.node,
                gres=args.audit_gres,
                time_limit="00:30:00",
                script=audit_cmd,
                timeout=1800,
                check=True,
            ), flush=True)

            if args.start:
                start_cmd = f"""
cd {shlex.quote(remote_root)}
mkdir -p logs
running=$(squeue -h -u "$USER" -n {shlex.quote(args.job_name)} -o '%A %T %N' || true)
if [ -n "$running" ]; then
  echo "already queued/running:"
  echo "$running"
  exit 0
fi
sbatch -p {shlex.quote(args.partition)} -N1 -w {shlex.quote(args.node)} --gres={shlex.quote(args.job_gres)} --cpus-per-task={int(args.cpus_per_task)} --job-name={shlex.quote(args.job_name)} --output={shlex.quote(remote_root)}/logs/slurm_{args.job_name}_%j.out --chdir={shlex.quote(remote_root)} --wrap {shlex.quote(f"env PROJECT_DIR={remote_root} PYTHON_BIN={args.python_bin} SEEDS={args.seeds} CUDA_DEVICES={args.cuda_devices} PARALLEL_JOBS={args.parallel_jobs} bash scripts/revision/launch_stage2_masked_st_transformer_webtris_l1_node007.sh")}
squeue -u "$USER" -n {shlex.quote(args.job_name)} -o '%A %P %j %u %T %M %D %R'
"""
                print(run(hpc, start_cmd, timeout=120, check=False), flush=True)
        finally:
            hpc.close()
    finally:
        gateway.close()


if __name__ == "__main__":
    sys.exit(main())
