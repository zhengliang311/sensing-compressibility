"""Upload a local pure-Python package into the HPC conda environment."""

from __future__ import annotations

import argparse
import importlib
import os
import posixpath
import shlex
import sys
from pathlib import Path

from deploy_stage2_masked_st_transformer_unified_to_hpc import connect_client, env_secret, run


def ensure_remote_dir(sftp, path: str) -> None:
    parts = [p for p in path.split("/") if p]
    cur = ""
    for part in parts:
        cur = f"{cur}/{part}" if cur else f"/{part}"
        try:
            sftp.stat(cur)
        except OSError:
            sftp.mkdir(cur)


def upload_dir(sftp, local_dir: Path, remote_dir: str) -> int:
    count = 0
    for root, _, files in os.walk(local_dir):
        rel_root = Path(root).relative_to(local_dir).as_posix()
        target_root = remote_dir if rel_root == "." else posixpath.join(remote_dir, rel_root)
        ensure_remote_dir(sftp, target_root)
        for name in files:
            local = Path(root) / name
            remote = posixpath.join(target_root, name)
            sftp.put(str(local), remote)
            count += 1
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package")
    parser.add_argument("--gateway-host", default="tf290q6n.zjz-service.cn")
    parser.add_argument("--gateway-port", type=int, default=23035)
    parser.add_argument("--gateway-user", default="erzhu419")
    parser.add_argument("--gateway-password-env", default="GPU2_PASSWORD")
    parser.add_argument("--hpc-host", default="202.197.46.16")
    parser.add_argument("--hpc-port", type=int, default=22)
    parser.add_argument("--hpc-user", default="zhengliang01")
    parser.add_argument("--hpc-password-env", default="HPC_PASSWORD")
    parser.add_argument("--python-bin", default="/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
    args = parser.parse_args()

    module = importlib.import_module(args.package)
    local_pkg = Path(module.__file__).resolve().parent
    local_site = local_pkg.parent
    dist_infos = sorted(local_site.glob(f"{args.package.replace('_', '-')}-*.dist-info"))
    print(f"local package: {local_pkg}", flush=True)
    print(f"local dist-info: {[p.name for p in dist_infos]}", flush=True)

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
            remote_site = run(
                hpc,
                f"{shlex.quote(args.python_bin)} - <<'PY'\nimport sysconfig\nprint(sysconfig.get_paths()['purelib'])\nPY",
                check=True,
            ).strip().splitlines()[-1]
            print(f"remote site-packages: {remote_site}", flush=True)
            sftp = hpc.open_sftp()
            try:
                n_pkg = upload_dir(sftp, local_pkg, posixpath.join(remote_site, local_pkg.name))
                print(f"uploaded package files: {n_pkg}", flush=True)
                for info in dist_infos:
                    n_info = upload_dir(sftp, info, posixpath.join(remote_site, info.name))
                    print(f"uploaded {info.name}: {n_info}", flush=True)
            finally:
                sftp.close()

            verify = f"""
{shlex.quote(args.python_bin)} - <<'PY'
import {args.package}
print({args.package}.__file__)
print(getattr({args.package}, '__version__', 'unknown'))
PY
"""
            print(run(hpc, verify, timeout=120, check=True), flush=True)
        finally:
            hpc.close()
    finally:
        gateway.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
