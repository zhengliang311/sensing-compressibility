"""Copy EEA hourly PM2.5 prepared data from GPU2 to the HPC workspace.

The EEA RawData download must run on GPU2 because the HPC login node cannot
reach the EEA HTTPS endpoints directly.  Once metadata and hourly `.npz` series
exist on GPU2, formal cache construction and downstream Stage 1/Stage 2 runs can
be centralized on the HPC filesystem.
"""

from __future__ import annotations

import argparse
import os
import posixpath
import stat
import sys

from deploy_stage2_masked_st_transformer_unified_to_hpc import connect_client, env_secret


DEFAULT_RELS = [
    "data/eea/metadata",
    "data/eea/series",
    "data/eea/checkpoints/pm25_hourly_2018_2024/germany_L0/2018_2024/station_mean_c050_gap720",
    "data/path_b_cache_external/eea_hourly_pm25_germany_L0_station_mean_c050_gap720_20180101_20241231.pkl",
]


def remote_join(root: str, rel: str) -> str:
    return posixpath.join(root.rstrip("/"), rel.replace("\\", "/"))


def mkdir_p(sftp, path: str) -> None:
    parts: list[str] = []
    cur = path
    while cur not in ("", "/"):
        parts.append(cur)
        cur = posixpath.dirname(cur)
    for part in reversed(parts):
        try:
            sftp.stat(part)
        except OSError:
            sftp.mkdir(part)


def walk_files(sftp, path: str):
    try:
        attrs = sftp.listdir_attr(path)
    except OSError:
        yield path
        return
    for attr in attrs:
        child = posixpath.join(path, attr.filename)
        if stat.S_ISDIR(attr.st_mode):
            yield from walk_files(sftp, child)
        elif stat.S_ISREG(attr.st_mode):
            yield child


def copy_file(
    src_sftp,
    dst_sftp,
    src: str,
    dst: str,
    *,
    chunk_size: int = 4 * 1024 * 1024,
    progress_label: str | None = None,
) -> tuple[bool, int]:
    src_stat = src_sftp.stat(src)
    try:
        dst_stat = dst_sftp.stat(dst)
        if dst_stat.st_size == src_stat.st_size:
            return False, int(src_stat.st_size)
    except OSError:
        pass
    mkdir_p(dst_sftp, posixpath.dirname(dst))
    tmp = f"{dst}.tmp.{os.getpid()}"
    done = 0
    next_report = 64 * 1024 * 1024
    with src_sftp.open(src, "rb") as r, dst_sftp.open(tmp, "wb") as w:
        while True:
            chunk = r.read(chunk_size)
            if not chunk:
                break
            w.write(chunk)
            done += len(chunk)
            if progress_label and done >= next_report:
                print(
                    f"copying {progress_label}: {done / 1024 / 1024:.1f}/"
                    f"{src_stat.st_size / 1024 / 1024:.1f} MB",
                    flush=True,
                )
                next_report += 64 * 1024 * 1024
    try:
        dst_sftp.remove(dst)
    except OSError:
        pass
    dst_sftp.rename(tmp, dst)
    return True, int(src_stat.st_size)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway-host", default="tf290q6n.zjz-service.cn")
    parser.add_argument("--gateway-port", type=int, default=23035)
    parser.add_argument("--gateway-user", default="erzhu419")
    parser.add_argument("--gateway-password-env", default="GPU2_PASSWORD")
    parser.add_argument("--gpu2-root", default="/home/erzhu419/sensing-compressibility-webtris")
    parser.add_argument("--hpc-host", default="202.197.46.16")
    parser.add_argument("--hpc-port", type=int, default=22)
    parser.add_argument("--hpc-user", default="zhengliang01")
    parser.add_argument("--hpc-password-env", default="HPC_PASSWORD")
    parser.add_argument("--hpc-root", default="/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris")
    parser.add_argument("--rel", action="append", default=None, help="Relative file or directory to copy; repeatable.")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--progress-every", type=int, default=200)
    args = parser.parse_args()

    rels = args.rel or DEFAULT_RELS
    gateway = connect_client(
        args.gateway_host,
        args.gateway_port,
        args.gateway_user,
        env_secret(args.gateway_password_env),
    )
    try:
        hpc_sock = gateway.get_transport().open_channel(
            "direct-tcpip",
            (args.hpc_host, args.hpc_port),
            ("127.0.0.1", 0),
        )
        hpc = connect_client(
            args.hpc_host,
            args.hpc_port,
            args.hpc_user,
            env_secret(args.hpc_password_env),
            sock=hpc_sock,
        )
        try:
            src_sftp = gateway.open_sftp()
            dst_sftp = hpc.open_sftp()
            try:
                copied = 0
                skipped = 0
                total_bytes = 0
                for rel in rels:
                    src_root = remote_join(args.gpu2_root, rel)
                    dst_root = remote_join(args.hpc_root, rel)
                    for src in walk_files(src_sftp, src_root):
                        child_rel = posixpath.relpath(src, args.gpu2_root)
                        dst = remote_join(args.hpc_root, child_rel)
                        changed, size = copy_file(
                            src_sftp,
                            dst_sftp,
                            src,
                            dst,
                            progress_label=child_rel,
                        )
                        copied += int(changed)
                        skipped += int(not changed)
                        total_bytes += size
                        seen = copied + skipped
                        if args.verbose or seen % max(1, args.progress_every) == 0:
                            status = "copied" if changed else "same"
                            print(
                                f"{status} files_seen={seen} copied={copied} skipped={skipped} "
                                f"last={child_rel} total={total_bytes / 1024 / 1024:.1f} MB",
                                flush=True,
                            )
                print(
                    f"done copied={copied} skipped={skipped} bytes={total_bytes} "
                    f"({total_bytes / 1024 / 1024:.1f} MB)",
                    flush=True,
                )
            finally:
                src_sftp.close()
                dst_sftp.close()
        finally:
            hpc.close()
    finally:
        gateway.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
