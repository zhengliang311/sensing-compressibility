"""Audit, deploy, and optionally launch the unified masked-ST-transformer jobs.

Passwords are read from environment variables and are never written to disk.
The script connects through the traffic-building GPU2 gateway and the HPC login
node. Files are uploaded to the shared HPC filesystem, and commands are run on
node007 through the cluster's own SSH path from the login node.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import os
import pickle
import posixpath
import shlex
import stat
import sys
import tempfile
from pathlib import Path

import paramiko


REPO_ROOT = Path(__file__).resolve().parents[2]

SCALE_IDS = [
    "pems_d4_all_mainline_L1",
    "pems_d4d7_mainline_L2",
    "tamu_voltage_N10000",
    "epa_us_2024_N807",
    "tamu_load_N1125",
    "pems_d4_us101_L0",
    "tamu_voltage_N2000",
    "epa_ca_2024_N103",
    "epa_us_multiyear_N689",
]

SMALL_FILES = [
    "configs/fullscale_systems_registry.csv",
    "figures/revision/stage1_l5_ablation/stage1_l5_ablation_9scales_best_summary.csv",
    "figures/revision/stage1_l5_ablation/stage1_l5_ablation_9scales_all_configs.csv",
    "scripts/revision/stage1_fullscale_sweep.py",
    "scripts/revision/stage1_l5_ablation.py",
    "scripts/revision/stage2_temporal_split.py",
    "scripts/revision/stage2_stage1_guided.py",
    "scripts/revision/stage2_graph_regularized_reconstruction.py",
    "scripts/revision/stage2_masked_st_transformer.py",
    "scripts/revision/run_stage2_masked_st_transformer_unified_batch.py",
    "scripts/revision/launch_stage2_masked_st_transformer_unified_node007.sh",
]

PANDAS_COMPAT_CACHE_PREFIXES = (
    "data/path_b_cache_fullscale/pems_",
)


def env_secret(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"missing environment variable {name}")
    return value


def connect_client(host: str, port: int, user: str, password: str, *, sock=None, timeout: int = 45) -> paramiko.SSHClient:
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(
        host,
        port=port,
        username=user,
        password=password,
        timeout=timeout,
        banner_timeout=timeout,
        auth_timeout=timeout,
        look_for_keys=False,
        allow_agent=False,
        sock=sock,
    )
    return client


def run(client: paramiko.SSHClient, cmd: str, *, timeout: int = 300, check: bool = True) -> str:
    stdin, stdout, stderr = client.exec_command(cmd, timeout=timeout)
    out = stdout.read().decode("utf-8", "replace")
    err = stderr.read().decode("utf-8", "replace")
    code = stdout.channel.recv_exit_status()
    if check and code != 0:
        raise RuntimeError(f"command failed ({code}): {cmd}\nSTDOUT:\n{out}\nSTDERR:\n{err}")
    if err:
        out += "\nSTDERR:\n" + err
    return out


def run_srun(
    client: paramiko.SSHClient,
    *,
    partition: str,
    node: str,
    gres: str,
    time_limit: str,
    script: str,
    timeout: int = 300,
    check: bool = True,
) -> str:
    cmd = (
        f"srun -p {shlex.quote(partition)} -N1 -w {shlex.quote(node)} "
        f"--gres={shlex.quote(gres)} --time={shlex.quote(time_limit)} "
        "bash -lc "
        + shlex.quote(script)
    )
    return run(client, cmd, timeout=timeout, check=check)


def sftp_mkdir_p(sftp: paramiko.SFTPClient, path: str) -> None:
    parts = []
    cur = path
    while cur not in ("", "/"):
        parts.append(cur)
        cur = posixpath.dirname(cur)
    for p in reversed(parts):
        try:
            sftp.stat(p)
        except OSError:
            sftp.mkdir(p)


def remote_path(remote_root: str, rel: str) -> str:
    return posixpath.join(remote_root, rel.replace("\\", "/"))


def upload_file(sftp: paramiko.SFTPClient, local_root: Path, remote_root: str, rel: str, *, force: bool = False, chmod: int | None = None) -> bool:
    local = local_root / rel
    if not local.exists():
        raise FileNotFoundError(local)
    remote = remote_path(remote_root, rel)
    sftp_mkdir_p(sftp, posixpath.dirname(remote))
    if not force:
        try:
            st = sftp.stat(remote)
            if st.st_size == local.stat().st_size:
                return False
        except OSError:
            pass
    sftp.put(str(local), remote)
    if chmod is not None:
        sftp.chmod(remote, chmod)
    return True


def upload_tree(sftp: paramiko.SFTPClient, local_root: Path, remote_root: str, rel_dir: str) -> tuple[int, int]:
    uploaded = 0
    skipped = 0
    root = local_root / rel_dir
    for local in root.rglob("*"):
        if not local.is_file():
            continue
        if "__pycache__" in local.parts or local.suffix in {".pyc", ".pyo"}:
            continue
        rel = local.relative_to(local_root).as_posix()
        changed = upload_file(sftp, local_root, remote_root, rel, force=True)
        uploaded += int(changed)
        skipped += int(not changed)
    return uploaded, skipped


def needs_pandas_pickle_compat(rel: str) -> bool:
    rel = rel.replace("\\", "/")
    return any(rel.startswith(prefix) for prefix in PANDAS_COMPAT_CACHE_PREFIXES)


def make_pandas_pickle_compatible(obj):
    import pandas as pd

    if isinstance(obj, pd.DataFrame):
        out = obj.copy()
        if str(out.columns.dtype) == "str":
            out.columns = pd.Index(list(out.columns), dtype=object)
        if str(out.index.dtype) == "str":
            out.index = pd.Index(list(out.index), dtype=object)
        for col, dtype in out.dtypes.items():
            if str(dtype) == "str":
                out[col] = out[col].astype(object)
        return out
    if isinstance(obj, pd.Series):
        out = obj.astype(object) if str(obj.dtype) == "str" else obj.copy()
        if str(out.index.dtype) == "str":
            out.index = pd.Index(list(out.index), dtype=object)
        return out
    if isinstance(obj, pd.Index):
        return pd.Index(list(obj), dtype=object) if str(obj.dtype) == "str" else obj
    if isinstance(obj, dict):
        return {k: make_pandas_pickle_compatible(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [make_pandas_pickle_compatible(v) for v in obj]
    if isinstance(obj, tuple):
        return tuple(make_pandas_pickle_compatible(v) for v in obj)
    return obj


def upload_compatible_pickle_cache(sftp: paramiko.SFTPClient, local_root: Path, remote_root: str, rel: str) -> bool:
    local = local_root / rel
    if not local.exists():
        raise FileNotFoundError(local)
    remote = remote_path(remote_root, rel)
    sftp_mkdir_p(sftp, posixpath.dirname(remote))
    with local.open("rb") as f:
        cache = pickle.load(f)
    cache = make_pandas_pickle_compatible(cache)
    with tempfile.NamedTemporaryFile(prefix="scomp_compat_", suffix=".pkl", delete=False) as tmp:
        tmp_path = Path(tmp.name)
        pickle.dump(cache, tmp, protocol=4)
    remote_tmp = f"{remote}.tmp.{os.getpid()}"
    try:
        sftp.put(str(tmp_path), remote_tmp)
        try:
            sftp.remove(remote)
        except OSError:
            pass
        sftp.rename(remote_tmp, remote)
    finally:
        tmp_path.unlink(missing_ok=True)
    return True


def read_registry() -> dict[str, dict[str, str]]:
    with (REPO_ROOT / "configs/fullscale_systems_registry.csv").open(newline="", encoding="utf-8-sig") as f:
        return {row["scale_id"]: row for row in csv.DictReader(f)}


def cache_files() -> list[str]:
    registry = read_registry()
    return [registry[scale]["cache_path"].replace("\\", "/") for scale in SCALE_IDS]


def local_size_manifest(rels: list[str]) -> str:
    lines = []
    for rel in rels:
        p = REPO_ROOT / rel
        lines.append(f"{rel}\t{p.stat().st_size if p.exists() else -1}")
    return "\n".join(lines)


def local_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway-host", default="tf290q6n.zjz-service.cn")
    parser.add_argument("--gateway-port", type=int, default=23035)
    parser.add_argument("--gateway-user", default="erzhu419")
    parser.add_argument("--gateway-password-env", default="GPU2_PASSWORD")
    parser.add_argument("--hpc-host", default="202.197.46.16")
    parser.add_argument("--hpc-port", type=int, default=22)
    parser.add_argument("--hpc-user", default="zhengliang01")
    parser.add_argument("--hpc-password-env", default="HPC_PASSWORD")
    parser.add_argument("--node", default="node007")
    parser.add_argument("--partition", default="gpu")
    parser.add_argument("--audit-gres", default="gpu:1")
    parser.add_argument("--job-gres", default="gpu:1")
    parser.add_argument("--job-name", default="scomp_st_unified")
    parser.add_argument("--cpus-per-task", type=int, default=4)
    parser.add_argument("--parallel-jobs", type=int, default=1)
    parser.add_argument("--cuda-devices", default="0")
    parser.add_argument("--remote-root", default="/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007")
    parser.add_argument("--python-bin", default="/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
    parser.add_argument("--seeds", default="0-2")
    parser.add_argument("--audit-only", action="store_true")
    parser.add_argument("--start", action="store_true")
    args = parser.parse_args()

    gpu2_password = env_secret(args.gateway_password_env)
    hpc_password = env_secret(args.hpc_password_env)

    print(f"local root: {REPO_ROOT}", flush=True)
    print("local cache manifest:", flush=True)
    print(local_size_manifest(cache_files()), flush=True)

    gateway = connect_client(args.gateway_host, args.gateway_port, args.gateway_user, gpu2_password)
    try:
        print("gateway:", run(gateway, "hostname; whoami; date '+%F %T %Z'", check=False), flush=True)
        hpc_sock = gateway.get_transport().open_channel("direct-tcpip", (args.hpc_host, args.hpc_port), ("127.0.0.1", 0))
        hpc = connect_client(args.hpc_host, args.hpc_port, args.hpc_user, hpc_password, sock=hpc_sock)
        try:
            print("hpc login:", run(hpc, "hostname; whoami; pwd; date '+%F %T %Z'", check=False), flush=True)
            remote_root = run(hpc, f"mkdir -p {shlex.quote(args.remote_root)} && cd {shlex.quote(args.remote_root)} && pwd", check=True).strip().splitlines()[-1]
            print(f"node remote_root={remote_root}", flush=True)
            print(run_srun(
                hpc,
                partition=args.partition,
                node=args.node,
                gres=args.audit_gres,
                time_limit="00:05:00",
                script="hostname; whoami; (command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi --query-gpu=index,name,memory.used,memory.total,utilization.gpu --format=csv,noheader,nounits) || true; df -h .",
                check=False,
            ), flush=True)
            print(run_srun(
                hpc,
                partition=args.partition,
                node=args.node,
                gres=args.audit_gres,
                time_limit="00:05:00",
                script=f"{shlex.quote(args.python_bin)} - <<'PY'\nimport sys, torch\nprint(sys.executable)\nprint('torch', torch.__version__, 'cuda', torch.cuda.is_available(), 'ngpu', torch.cuda.device_count())\nPY",
                timeout=300,
                check=False,
            ), flush=True)

            if not args.audit_only:
                sftp = hpc.open_sftp()
                try:
                    uploaded, skipped = upload_tree(sftp, REPO_ROOT, remote_root, "sensingcompress")
                    print(f"uploaded sensingcompress files={uploaded} skipped={skipped}", flush=True)
                    for rel in SMALL_FILES:
                        chmod = 0o755 if rel.endswith(".sh") else None
                        changed = upload_file(sftp, REPO_ROOT, remote_root, rel, force=True, chmod=chmod)
                        print(f"upload small {'changed' if changed else 'same'} {rel}", flush=True)
                    for rel in cache_files():
                        if needs_pandas_pickle_compat(rel):
                            local_size = (REPO_ROOT / rel).stat().st_size
                            try:
                                remote_size = sftp.stat(remote_path(remote_root, rel)).st_size
                            except OSError:
                                remote_size = -1
                            if remote_size >= int(local_size * 0.90):
                                print(f"upload cache skip existing-pems {rel} remote_size={remote_size}", flush=True)
                                continue
                        changed = upload_file(sftp, REPO_ROOT, remote_root, rel, force=False)
                        print(f"upload cache {'changed/missing' if changed else 'same-size'} {rel}", flush=True)
                    for ckpt_dir in [
                        "figures/revision/stage2_stage1_guided/selection_checkpoints",
                        "figures/revision/stage2_stage1_guided/selection_checkpoints_hpc_nonlinear",
                    ]:
                        local_dir = REPO_ROOT / ckpt_dir
                        if local_dir.exists():
                            for local in sorted(local_dir.glob("*.npz")):
                                rel = local.relative_to(REPO_ROOT).as_posix()
                                upload_file(sftp, REPO_ROOT, remote_root, rel, force=True)
                    print("uploaded selection checkpoints", flush=True)
                finally:
                    sftp.close()

            audit_cmd = f"""
cd {remote_root}
{args.python_bin} - <<'PY'
import csv, pathlib, sys, numpy as np, pandas as pd, torch
root=pathlib.Path('.').resolve()
sys.path.insert(0, str(root / 'scripts' / 'revision'))
import stage2_temporal_split as s2
scales={SCALE_IDS!r}
reg={{r['scale_id']:r for r in csv.DictReader(open(root/'configs/fullscale_systems_registry.csv', newline='', encoding='utf-8-sig'))}}
print('REMOTE_ROOT', root)
print('SCRIPTS')
for rel in {SMALL_FILES!r}:
    p=root/rel
    print(rel, p.exists(), p.stat().st_size if p.exists() else -1)
print('CACHES')
for scale in scales:
    rel=reg[scale]['cache_path']
    p=root/rel
    print(scale, rel, p.exists(), p.stat().st_size if p.exists() else -1)
    if not p.exists():
        raise SystemExit('missing cache '+scale)
    cache=s2.load_cache(p)
    key='X_raw' if 'X_raw' in cache else 'X'
    X=np.asarray(cache[key])
    print('  key', key, 'shape', X.shape, 'finite', bool(np.isfinite(X).all()), 'meta', cache.get('meta',{{}}).get('system'))
print('STAGE1_SUMMARY_ROWS', len(pd.read_csv(root/'figures/revision/stage1_l5_ablation/stage1_l5_ablation_9scales_best_summary.csv')))
print('STAGE1_ALL_ROWS', len(pd.read_csv(root/'figures/revision/stage1_l5_ablation/stage1_l5_ablation_9scales_all_configs.csv')))
print('CKPTS', len(list((root/'figures/revision/stage2_stage1_guided/selection_checkpoints').glob('*.npz'))), len(list((root/'figures/revision/stage2_stage1_guided/selection_checkpoints_hpc_nonlinear').glob('*.npz'))))
for rel in ['scripts/revision/stage2_masked_st_transformer.py','scripts/revision/run_stage2_masked_st_transformer_unified_batch.py']:
    compile((root/rel).read_text(), rel, 'exec')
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
sbatch -p {shlex.quote(args.partition)} -N1 -w {shlex.quote(args.node)} --gres={shlex.quote(args.job_gres)} --cpus-per-task={int(args.cpus_per_task)} --job-name={shlex.quote(args.job_name)} --output={shlex.quote(remote_root)}/logs/slurm_{args.job_name}_%j.out --chdir={shlex.quote(remote_root)} --wrap {shlex.quote(f"env PROJECT_DIR={remote_root} PYTHON_BIN={args.python_bin} SEEDS={args.seeds} CUDA_DEVICES={args.cuda_devices} PARALLEL_JOBS={args.parallel_jobs} bash scripts/revision/launch_stage2_masked_st_transformer_unified_node007.sh")}
squeue -u "$USER" -n {shlex.quote(args.job_name)} -o '%A %P %j %u %T %M %D %R'
"""
                print(run(hpc, start_cmd, timeout=120, check=False), flush=True)
        finally:
            hpc.close()
    finally:
        gateway.close()


if __name__ == "__main__":
    main()
