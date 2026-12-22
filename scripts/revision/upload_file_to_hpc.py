"""Upload one local file to the HPC workspace through the GPU2 gateway."""

from __future__ import annotations

import argparse
import posixpath
import sys
from pathlib import Path

from deploy_stage2_masked_st_transformer_unified_to_hpc import connect_client, env_secret, run


def ensure_remote_dir(sftp, remote_dir: str) -> None:
    parts = [p for p in remote_dir.split("/") if p]
    cur = ""
    for part in parts:
        cur = f"{cur}/{part}" if cur else f"/{part}"
        try:
            sftp.stat(cur)
        except OSError:
            sftp.mkdir(cur)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("local_path", type=Path)
    parser.add_argument("remote_path")
    parser.add_argument("--gateway-host", default="tf290q6n.zjz-service.cn")
    parser.add_argument("--gateway-port", type=int, default=23035)
    parser.add_argument("--gateway-user", default="erzhu419")
    parser.add_argument("--gateway-password-env", default="GPU2_PASSWORD")
    parser.add_argument("--hpc-host", default="202.197.46.16")
    parser.add_argument("--hpc-port", type=int, default=22)
    parser.add_argument("--hpc-user", default="zhengliang01")
    parser.add_argument("--hpc-password-env", default="HPC_PASSWORD")
    args = parser.parse_args()

    local = args.local_path.resolve()
    if not local.exists():
        raise FileNotFoundError(local)

    gpu2_password = env_secret(args.gateway_password_env)
    hpc_password = env_secret(args.hpc_password_env)
    gateway = connect_client(args.gateway_host, args.gateway_port, args.gateway_user, gpu2_password)
    try:
        sock = gateway.get_transport().open_channel(
            "direct-tcpip",
            (args.hpc_host, args.hpc_port),
            ("127.0.0.1", 0),
        )
        hpc = connect_client(args.hpc_host, args.hpc_port, args.hpc_user, hpc_password, sock=sock)
        try:
            remote_path = args.remote_path
            remote_dir = posixpath.dirname(remote_path)
            sftp = hpc.open_sftp()
            try:
                ensure_remote_dir(sftp, remote_dir)
                sftp.put(str(local), remote_path)
            finally:
                sftp.close()
            print(run(hpc, f"ls -lh {remote_path!r}", timeout=60, check=False), flush=True)
        finally:
            hpc.close()
    finally:
        gateway.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
