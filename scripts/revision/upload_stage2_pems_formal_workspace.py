"""Upload the fixed PeMS L1 boundary inputs to an isolated HPC workspace.

The uploader is deliberately specific to the current PeMS L1 experiment.  It
creates one new remote workspace, uploads the reviewed materializer, approved
standalone execution extensions, and its 29 fixed source files, and never
replaces a remote file.  A resumed call
skips a task-produced file whose name and byte count match; the materializer's
mandatory source preflight subsequently verifies every source SHA-256 before
any scientific calculation.

The default command is local and read-only.  ``--upload`` opens the GPU2 -> HPC
connection and mutates only :data:`REMOTE_ROOT`; it does not run a scientific
calculation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import posixpath
import shlex
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.revision import stage2_pems_l1_raw_boundary_materializer as materializer

LOCAL_ROOT = Path(__file__).resolve().parents[2]
REMOTE_ROOT = (
    "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
)
MARKER_NAME = ".sensing_compressibility_stage2_workspace.json"
SOURCE_INVENTORY_SHA256 = materializer.source_inventory_sha256(
    [materializer.source_record(spec) for spec in materializer.FIXED_SOURCE_SPECS]
)
MARKER = {
    "schema": "sensing_compressibility_stage2_hpc_workspace_v1",
    "purpose": "pems_l1_formal_train_validation_future_boundary",
    "source_inventory_sha256": SOURCE_INVENTORY_SHA256,
}
CODE_FILES = (
    "scripts/revision/stage2_pems_l1_raw_boundary_materializer.py",
    "scripts/revision/stage2_simbench_power_l0_boundary_adapter.py",
    "scripts/revision/stage2_simbench_power_l0_guidance_file_worker.py",
    "scripts/revision/stage2_simbench_power_l0_multilayer_graph.py",
    "scripts/revision/stage2_train_only_multilayer_cpu_parallel.py",
)


class UploadError(RuntimeError):
    """The local inventory or remote non-overwrite contract failed."""


@dataclass(frozen=True, slots=True)
class UploadItem:
    relative_path: str
    byte_count: int
    sha256: str
    role: str


def _sha256_file(path: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    byte_count = 0
    with path.open("rb") as stream:
        while chunk := stream.read(8 * 1024 * 1024):
            digest.update(chunk)
            byte_count += len(chunk)
    return byte_count, digest.hexdigest()


def _sha256_prefix(path: Path, byte_count: int) -> str:
    digest = hashlib.sha256()
    remaining = byte_count
    with path.open("rb") as stream:
        while remaining:
            chunk = stream.read(min(8 * 1024 * 1024, remaining))
            if not chunk:
                raise UploadError(f"local file ended before byte {byte_count}: {path}")
            digest.update(chunk)
            remaining -= len(chunk)
    return digest.hexdigest()


def _safe_relative_path(value: str) -> str:
    parts = PurePosixPath(value).parts
    if not parts or value.startswith("/") or any(part in {"", ".", ".."} for part in parts):
        raise UploadError(f"unsafe relative path: {value!r}")
    return "/".join(parts)


def build_inventory(*, only_path: str | None = None) -> tuple[UploadItem, ...]:
    selected_path = _safe_relative_path(only_path) if only_path is not None else None
    items: list[UploadItem] = []
    for spec in materializer.FIXED_SOURCE_SPECS:
        relative = _safe_relative_path(spec.relative_path)
        if selected_path is not None and relative != selected_path:
            continue
        path = LOCAL_ROOT / Path(*PurePosixPath(relative).parts)
        observed_bytes, observed_sha = _sha256_file(path)
        if observed_bytes != spec.byte_count or observed_sha != spec.sha256:
            raise UploadError(f"fixed source differs: {relative}")
        items.append(UploadItem(relative, observed_bytes, observed_sha, spec.role))
    for relative_value in CODE_FILES:
        relative = _safe_relative_path(relative_value)
        if selected_path is not None and relative != selected_path:
            continue
        path = LOCAL_ROOT / Path(*PurePosixPath(relative).parts)
        observed_bytes, observed_sha = _sha256_file(path)
        items.append(UploadItem(relative, observed_bytes, observed_sha, "code"))
    if len({item.relative_path for item in items}) != len(items):
        raise UploadError("upload inventory contains duplicate paths")
    if selected_path is not None and not items:
        raise UploadError(f"--only-path is not in the fixed upload inventory: {selected_path}")
    return tuple(items)


def _run(client: Any, command: str, *, timeout: int = 120) -> str:
    _stdin, stdout, stderr = client.exec_command(command, timeout=timeout)
    out = stdout.read().decode("utf-8", "replace")
    err = stderr.read().decode("utf-8", "replace")
    code = stdout.channel.recv_exit_status()
    if code != 0:
        raise UploadError(f"remote command failed ({code}): {err.strip() or out.strip()}")
    return out


def _remote_sha256(client: Any, path: str) -> str:
    output = _run(client, f"sha256sum -- {shlex.quote(path)}")
    fields = output.strip().split()
    if len(fields) < 2 or len(fields[0]) != 64:
        raise UploadError(f"remote SHA-256 output is invalid for {path}")
    return fields[0]


def _mkdirs(sftp: Any, directory: str) -> None:
    current = ""
    for part in PurePosixPath(directory).parts:
        if part == "/":
            current = "/"
            continue
        current = posixpath.join(current, part)
        try:
            sftp.stat(current)
        except OSError:
            sftp.mkdir(current)


def _read_remote_bytes(sftp: Any, path: str, maximum: int) -> bytes:
    try:
        stat_result = sftp.stat(path)
    except OSError as exc:
        raise UploadError(f"remote marker is missing: {path}") from exc
    if stat_result.st_size > maximum:
        raise UploadError("remote marker is unexpectedly large")
    with sftp.open(path, "rb") as stream:
        return stream.read(maximum + 1)


def _ensure_workspace(sftp: Any) -> None:
    marker_path = posixpath.join(REMOTE_ROOT, MARKER_NAME)
    marker_bytes = (json.dumps(MARKER, sort_keys=True, separators=(",", ":")) + "\n").encode()
    try:
        sftp.stat(REMOTE_ROOT)
    except OSError:
        sftp.mkdir(REMOTE_ROOT)
        with sftp.open(marker_path, "wx") as stream:
            stream.write(marker_bytes)
            stream.flush()
    else:
        if _read_remote_bytes(sftp, marker_path, 4096) != marker_bytes:
            raise UploadError("existing remote workspace marker differs")


def _upload_one(sftp: Any, client: Any, item: UploadItem) -> str:
    target = posixpath.join(REMOTE_ROOT, item.relative_path)
    _mkdirs(sftp, posixpath.dirname(target))
    try:
        existing = sftp.stat(target)
    except OSError:
        existing = None
    if existing is not None:
        if existing.st_size != item.byte_count:
            raise UploadError(f"existing remote file has a different byte count: {target}")
        return "skipped_existing_size_match"

    local = LOCAL_ROOT / Path(*PurePosixPath(item.relative_path).parts)
    temporary = f"{target}.uploading-{item.sha256[:16]}"
    try:
        staged = sftp.stat(temporary)
    except OSError:
        staged = None
    offset = 0 if staged is None else staged.st_size
    if offset > item.byte_count:
        raise UploadError(f"resumable temporary file is too large: {temporary}")
    if offset and _remote_sha256(client, temporary) != _sha256_prefix(local, offset):
        raise UploadError(f"resumable temporary prefix differs: {temporary}")
    if offset < item.byte_count:
        mode = "wx" if staged is None else "ab"
        with local.open("rb") as source, sftp.open(temporary, mode) as destination:
            source.seek(offset)
            destination.set_pipelined(True)
            while chunk := source.read(1024 * 1024):
                destination.write(chunk)
            destination.flush()
    staged = sftp.stat(temporary)
    if staged.st_size != item.byte_count or _remote_sha256(client, temporary) != item.sha256:
        raise UploadError(f"uploaded temporary file differs: {temporary}")
    try:
        sftp.rename(temporary, target)
    except OSError as exc:
        raise UploadError(
            f"exclusive publication failed; preserve and reconcile {temporary}"
        ) from exc
    final = sftp.stat(target)
    if final.st_size != item.byte_count or _remote_sha256(client, target) != item.sha256:
        raise UploadError(f"published remote file differs: {target}")
    return "uploaded"


def upload(items: tuple[UploadItem, ...], *, max_new_files: int | None = None) -> dict[str, Any]:
    try:
        import paramiko
    except ImportError as exc:  # pragma: no cover - transport runtime only
        raise UploadError("Paramiko is required by the transport runtime") from exc

    gateway_password = os.environ.get("GPU2_PASSWORD")
    hpc_password = os.environ.get("HPC_PASSWORD")
    if not gateway_password or not hpc_password:
        raise UploadError("GPU2_PASSWORD and HPC_PASSWORD must be set")

    def connect(host: str, port: int, user: str, password: str, *, sock: Any = None) -> Any:
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        client.connect(
            host,
            port=port,
            username=user,
            password=password,
            look_for_keys=False,
            allow_agent=False,
            timeout=45,
            banner_timeout=45,
            auth_timeout=45,
            sock=sock,
        )
        return client

    gateway = connect("tf290q6n.zjz-service.cn", 23035, "erzhu419", gateway_password)
    try:
        channel = gateway.get_transport().open_channel(
            "direct-tcpip", ("202.197.46.16", 22), ("127.0.0.1", 0)
        )
        hpc = connect("202.197.46.16", 22, "zhengliang01", hpc_password, sock=channel)
        try:
            sftp = hpc.open_sftp()
            try:
                _ensure_workspace(sftp)
                statuses: list[dict[str, str]] = []
                uploaded = 0
                for item in items:
                    target = posixpath.join(REMOTE_ROOT, item.relative_path)
                    try:
                        sftp.stat(target)
                    except OSError:
                        target_exists = False
                    else:
                        target_exists = True
                    if (
                        not target_exists
                        and max_new_files is not None
                        and uploaded >= max_new_files
                    ):
                        status = "deferred_missing"
                    else:
                        status = _upload_one(sftp, hpc, item)
                        uploaded += status == "uploaded"
                    statuses.append({"path": item.relative_path, "status": status})
            finally:
                sftp.close()
        finally:
            hpc.close()
    finally:
        gateway.close()
    return {
        "event": "stage2_pems_formal_workspace_uploaded",
        "remote_root": REMOTE_ROOT,
        "uploaded": sum(item["status"] == "uploaded" for item in statuses),
        "skipped_existing_size_match": sum(
            item["status"] == "skipped_existing_size_match" for item in statuses
        ),
        "deferred_missing": sum(item["status"] == "deferred_missing" for item in statuses),
        "files": statuses,
    }


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upload", action="store_true")
    parser.add_argument(
        "--max-new-files",
        type=int,
        help="limit newly uploaded files in this connection; existing identical files are skipped",
    )
    parser.add_argument(
        "--only-path",
        help="validate and process one fixed inventory path instead of rereading all sources",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    try:
        items = build_inventory(only_path=args.only_path)
        if args.max_new_files is not None and args.max_new_files <= 0:
            raise UploadError("--max-new-files must be positive")
        result: dict[str, Any] = {
            "event": "stage2_pems_formal_workspace_plan",
            "upload_requested": args.upload,
            "file_count": len(items),
            "total_bytes": sum(item.byte_count for item in items),
            "remote_root": REMOTE_ROOT,
            "roles": {
                role: sum(item.role == role for item in items)
                for role in ("metadata", "training", "validation", "future", "code")
            },
        }
        if args.upload:
            result.update(upload(items, max_new_files=args.max_new_files))
        print(json.dumps(result, ensure_ascii=False, sort_keys=True), flush=True)
        return 0
    except (EOFError, OSError, UploadError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}), file=sys.stderr, flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
