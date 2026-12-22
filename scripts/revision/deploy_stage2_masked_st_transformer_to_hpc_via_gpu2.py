"""Deploy the PeMS L1 masked ST transformer pilot to HPC node007 via GPU2.

This helper intentionally stores no passwords. Provide them through environment
variables when running:

    GPU2_PASSWORD=... HPC_PASSWORD=... python scripts/revision/deploy_...

The script:
1. logs into the traffic-building GPU2 jump host;
2. stops the two GPU2 nonlinear pilot tasks if their PID files exist;
3. opens an SSH tunnel to the HPC login host and then to node007;
4. uploads the minimal project bundle needed for the PeMS L1 pilot;
5. starts the Phase N2a four-GPU PeMS L1 stability run on node007.
"""

from __future__ import annotations

import argparse
import os
import posixpath
import stat
import sys
from pathlib import Path

import paramiko


DEFAULT_LOCAL_ROOT = Path(__file__).resolve().parents[2]


def env_secret(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"missing environment variable {name}")
    return value


def connect_client(
    *,
    host: str,
    port: int,
    user: str,
    password: str,
    sock=None,
    timeout: int = 45,
) -> paramiko.SSHClient:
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


def should_skip(path: Path) -> bool:
    parts = set(path.parts)
    return "__pycache__" in parts or ".git" in parts or path.suffix in {".pyc", ".pyo"}


def upload_file(sftp: paramiko.SFTPClient, local_root: Path, remote_root: str, rel: str, *, chmod: int | None = None) -> None:
    local = local_root / rel
    if not local.exists():
        raise FileNotFoundError(local)
    remote = posixpath.join(remote_root, rel.replace("\\", "/"))
    sftp_mkdir_p(sftp, posixpath.dirname(remote))
    sftp.put(str(local), remote)
    if chmod is not None:
        sftp.chmod(remote, chmod)


def upload_tree(sftp: paramiko.SFTPClient, local_root: Path, remote_root: str, rel_dir: str) -> None:
    root = local_root / rel_dir
    if not root.exists():
        raise FileNotFoundError(root)
    for local in root.rglob("*"):
        if local.is_file() and not should_skip(local):
            rel = local.relative_to(local_root).as_posix()
            upload_file(sftp, local_root, remote_root, rel)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-root", type=Path, default=DEFAULT_LOCAL_ROOT)
    parser.add_argument("--gateway-host", default="tf290q6n.zjz-service.cn")
    parser.add_argument("--gateway-port", type=int, default=23035)
    parser.add_argument("--gateway-user", default="erzhu419")
    parser.add_argument("--gateway-password-env", default="GPU2_PASSWORD")
    parser.add_argument("--hpc-host", default="202.197.46.16")
    parser.add_argument("--hpc-port", type=int, default=22)
    parser.add_argument("--hpc-user", default="zhengliang01")
    parser.add_argument("--hpc-password-env", default="HPC_PASSWORD")
    parser.add_argument("--node", default="node007")
    parser.add_argument("--remote-root", default="~/sensing-compressibility-node007")
    parser.add_argument("--python-bin", default="python3")
    parser.add_argument("--launcher-script", default="scripts/revision/launch_stage2_masked_st_transformer_pems_l1_hpc_node007_4gpu.sh")
    parser.add_argument("--no-start", action="store_true")
    parser.add_argument("--no-stop-gpu2", action="store_true")
    args = parser.parse_args()

    local_root = args.local_root.resolve()
    gpu2_password = env_secret(args.gateway_password_env)
    hpc_password = env_secret(args.hpc_password_env)

    print(f"connecting gateway {args.gateway_user}@{args.gateway_host}:{args.gateway_port}", flush=True)
    gateway = connect_client(
        host=args.gateway_host,
        port=args.gateway_port,
        user=args.gateway_user,
        password=gpu2_password,
    )

    if not args.no_stop_gpu2:
        print("stopping GPU2 nonlinear pilot tasks if present", flush=True)
        stop_cmd = r"""
cd /home/erzhu419/sensing-compressibility-v10k 2>/dev/null || exit 0
for f in logs/stage2_masked_st_transformer_pems_l1_none.pid logs/stage2_masked_st_transformer_pems_l1_stage1.pid logs/stage2_masked_st_transformer_pems_l1_wait.pid; do
  if [ -f "$f" ]; then
    pid=$(cat "$f" 2>/dev/null || true)
    if [ -n "$pid" ] && ps -p "$pid" >/dev/null 2>&1; then
      echo "killing $f pid=$pid"
      kill "$pid" || true
    fi
  fi
done
"""
        print(run(gateway, stop_cmd, check=False), flush=True)

    print(f"opening gateway tunnel to HPC login {args.hpc_host}:{args.hpc_port}", flush=True)
    hpc_sock = gateway.get_transport().open_channel(
        "direct-tcpip",
        (args.hpc_host, args.hpc_port),
        ("127.0.0.1", 0),
    )
    hpc = connect_client(
        host=args.hpc_host,
        port=args.hpc_port,
        user=args.hpc_user,
        password=hpc_password,
        sock=hpc_sock,
    )
    print(run(hpc, "hostname; whoami; pwd; date '+%F %T %Z'", check=False), flush=True)

    print(f"opening HPC login tunnel to compute node {args.node}", flush=True)
    node_sock = hpc.get_transport().open_channel(
        "direct-tcpip",
        (args.node, 22),
        ("127.0.0.1", 0),
    )
    node = connect_client(
        host=args.node,
        port=22,
        user=args.hpc_user,
        password=hpc_password,
        sock=node_sock,
    )

    remote_root = run(node, f"mkdir -p {args.remote_root} && cd {args.remote_root} && pwd", check=True).strip().splitlines()[-1]
    print(f"remote_root={remote_root}", flush=True)
    print(run(node, "hostname; whoami; nvidia-smi --query-gpu=index,name,memory.total --format=csv,noheader,nounits 2>/dev/null || true", check=False), flush=True)

    print("uploading minimal PeMS L1 pilot bundle", flush=True)
    sftp = node.open_sftp()
    try:
        upload_tree(sftp, local_root, remote_root, "sensingcompress")
        for rel in [
            "scripts/revision/stage2_masked_st_transformer.py",
            "scripts/revision/stage2_graph_regularized_reconstruction.py",
            "scripts/revision/stage2_temporal_split.py",
            "scripts/revision/stage2_stage1_guided.py",
            "scripts/revision/launch_stage2_masked_st_transformer_pems_l1_hpc_node007.sh",
            "scripts/revision/launch_stage2_masked_st_transformer_pems_l1_hpc_node007_4gpu.sh",
            "configs/fullscale_systems_registry.csv",
            "figures/revision/stage1_l5_ablation/stage1_l5_ablation_9scales_best_summary.csv",
            "data/path_b_cache_fullscale/pems_d4_all_mainline_L1_20260413_20260510_N2291.pkl",
        ]:
            chmod = 0o755 if rel.endswith(".sh") else None
            print(f"  upload {rel}", flush=True)
            upload_file(sftp, local_root, remote_root, rel, chmod=chmod)
        ckpt_dir = local_root / "figures/revision/stage2_stage1_guided/selection_checkpoints"
        for local in sorted(ckpt_dir.glob("*pems_d4_all_mainline_L1*.npz")):
            rel = local.relative_to(local_root).as_posix()
            print(f"  upload {rel}", flush=True)
            upload_file(sftp, local_root, remote_root, rel)
    finally:
        sftp.close()

    print("remote compile/import check", flush=True)
    check_cmd = f"""
cd {remote_root}
{args.python_bin} - <<'PYREMOTE'
from pathlib import Path
for name in ['sensingcompress/nn/masked_st_transformer.py', 'scripts/revision/stage2_masked_st_transformer.py']:
    p = Path(name)
    compile(p.read_text(), str(p), 'exec')
print('compile OK')
import torch
print('torch', torch.__version__, 'cuda', torch.cuda.is_available(), 'ngpu', torch.cuda.device_count())
PYREMOTE
"""
    print(run(node, check_cmd, timeout=1800, check=True), flush=True)

    if not args.no_start:
        print("starting node007 Phase N2a four-GPU pilot", flush=True)
        start_cmd = f"""
cd {remote_root}
mkdir -p logs
nohup env PROJECT_DIR={remote_root} PYTHON_BIN={args.python_bin} bash {args.launcher_script} > logs/stage2_masked_st_transformer_hpc_launcher_$(date +%Y%m%d_%H%M%S).log 2>&1 &
echo launcher_pid=$!
sleep 3
ps -eo pid,ppid,stat,pcpu,pmem,etime,cmd | grep -E '[s]tage2_masked_st_transformer.py|[l]aunch_stage2_masked' || true
ls -lh logs/stage2_masked_st_transformer_pems_l1_*.pid 2>/dev/null || true
"""
        print(run(node, start_cmd, check=False), flush=True)

    node.close()
    hpc.close()
    gateway.close()
    print("done", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise
