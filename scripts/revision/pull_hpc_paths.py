"""Pull files or directories from the HPC workspace via the GPU2 gateway."""

from __future__ import annotations

import argparse
import posixpath
import stat
import sys
from pathlib import Path

from deploy_stage2_masked_st_transformer_unified_to_hpc import (
    REPO_ROOT,
    connect_client,
    env_secret,
)


REMOTE_ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris"


def remote_exists(sftp, remote_path: str) -> bool:
    try:
        sftp.stat(remote_path)
        return True
    except FileNotFoundError:
        return False


def pull_file(sftp, remote_root: str, rel: str, local_root: Path) -> None:
    remote = posixpath.join(remote_root, rel)
    local = local_root / rel.replace("/", "\\")
    local.parent.mkdir(parents=True, exist_ok=True)
    sftp.get(remote, str(local))
    print(f"pulled file {rel} size={local.stat().st_size}", flush=True)


def pull_dir(sftp, remote_root: str, rel: str, local_root: Path) -> None:
    remote_dir = posixpath.join(remote_root, rel)
    stack = [rel]
    while stack:
        cur_rel = stack.pop()
        cur_remote = posixpath.join(remote_root, cur_rel)
        for item in sftp.listdir_attr(cur_remote):
            child_rel = posixpath.join(cur_rel, item.filename)
            child_remote = posixpath.join(remote_root, child_rel)
            mode = item.st_mode
            if stat.S_ISDIR(mode):
                stack.append(child_rel)
            elif stat.S_ISREG(mode):
                local = local_root / child_rel.replace("/", "\\")
                local.parent.mkdir(parents=True, exist_ok=True)
                sftp.get(child_remote, str(local))
                print(f"pulled file {child_rel} size={local.stat().st_size}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", help="Remote paths relative to the HPC repository root.")
    parser.add_argument("--gateway-host", default="tf290q6n.zjz-service.cn")
    parser.add_argument("--gateway-port", type=int, default=23035)
    parser.add_argument("--gateway-user", default="erzhu419")
    parser.add_argument("--gateway-password-env", default="GPU2_PASSWORD")
    parser.add_argument("--hpc-host", default="202.197.46.16")
    parser.add_argument("--hpc-port", type=int, default=22)
    parser.add_argument("--hpc-user", default="zhengliang01")
    parser.add_argument("--hpc-password-env", default="HPC_PASSWORD")
    parser.add_argument("--remote-root", default=REMOTE_ROOT)
    parser.add_argument("--local-root", type=Path, default=REPO_ROOT)
    args = parser.parse_args()

    gateway = connect_client(
        args.gateway_host,
        args.gateway_port,
        args.gateway_user,
        env_secret(args.gateway_password_env),
    )
    try:
        sock = gateway.get_transport().open_channel(
            "direct-tcpip",
            (args.hpc_host, args.hpc_port),
            ("127.0.0.1", 0),
        )
        hpc = connect_client(
            args.hpc_host,
            args.hpc_port,
            args.hpc_user,
            env_secret(args.hpc_password_env),
            sock=sock,
        )
        try:
            sftp = hpc.open_sftp()
            try:
                for raw_rel in args.paths:
                    rel = raw_rel.replace("\\", "/").strip("/")
                    remote = posixpath.join(args.remote_root, rel)
                    if not remote_exists(sftp, remote):
                        print(f"missing remote path: {rel}", flush=True)
                        continue
                    mode = sftp.stat(remote).st_mode
                    if stat.S_ISDIR(mode):
                        pull_dir(sftp, args.remote_root, rel, args.local_root)
                    elif stat.S_ISREG(mode):
                        pull_file(sftp, args.remote_root, rel, args.local_root)
                    else:
                        print(f"skip non-file path: {rel}", flush=True)
            finally:
                sftp.close()
        finally:
            hpc.close()
    finally:
        gateway.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
