"""Upload the active formal Stage 2 Python chain to the r2 workspace.

The inventory starts from the scientific entry points and recursively follows
repository-local Python imports.  Tests, documentation, configurations, data,
and checkpoints are excluded.  The existing r2 workspace marker must already
match the raw-boundary workspace.  Remote files are never replaced: matching
code is skipped, while a different existing target stops the upload.

The default command only constructs and prints the local deployment inventory.
``--upload`` is the sole network action.  The remote code inventory is written
after every code file and acts as the completion marker for this deployment.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import io
import json
import os
import posixpath
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.revision import upload_stage2_pems_formal_workspace as raw_workspace

LOCAL_ROOT = Path(__file__).resolve().parents[2]
EXPECTED_LOCAL_ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
REMOTE_ROOT = raw_workspace.REMOTE_ROOT
WORKSPACE_MARKER_NAME = raw_workspace.MARKER_NAME
WORKSPACE_MARKER = raw_workspace.MARKER
REMOTE_CODE_INVENTORY = ".sensing_compressibility_stage2_code_inventory.json"
INVENTORY_SCHEMA = "sensing_compressibility_stage2_formal_code_inventory_v1"

REQUIRED_ENTRYPOINTS = (
    "scripts/revision/stage2_train_only_multilayer_v2.py",
    "scripts/revision/stage2_train_only_guidance_file_worker.py",
    "scripts/revision/stage2_pems_l1_stage1_guided_service_publisher.py",
    "scripts/revision/stage2_pems_l1_scientific_requirements_publisher.py",
    "scripts/revision/stage2_train_only_sample_lmmse_file_worker.py",
    "scripts/revision/stage2_train_only_graph_signal_file_worker.py",
    "scripts/revision/stage2_pems_l1_validation_resample_file_worker.py",
    "scripts/revision/stage2_simbench_power_l0_guidance_file_worker.py",
)
OPTIONAL_TRANSFORMER_ENTRYPOINT = "scripts/revision/stage2_train_only_transformer_file_worker.py"
LOCAL_IMPORT_ROOTS = frozenset({"scripts", "sensingcompress"})


class CodeUploadError(RuntimeError):
    """The local dependency inventory or remote no-replace contract failed."""


@dataclass(frozen=True, slots=True)
class UploadItem:
    relative_path: str
    payload: bytes
    sha256: str
    role: str

    @property
    def byte_count(self) -> int:
        return len(self.payload)


def _canonical_json_bytes(value: dict[str, Any]) -> bytes:
    return json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def _safe_relative_path(value: str) -> str:
    path = PurePosixPath(value)
    if path.is_absolute() or not path.parts or any(part in {"", ".", ".."} for part in path.parts):
        raise CodeUploadError(f"unsafe repository-relative path: {value!r}")
    return path.as_posix()


def _local_path(relative_path: str) -> Path:
    return LOCAL_ROOT / Path(*PurePosixPath(relative_path).parts)


def _module_file(module_name: str) -> str | None:
    if not module_name or module_name.split(".", 1)[0] not in LOCAL_IMPORT_ROOTS:
        return None
    base = "/".join(module_name.split("."))
    module = f"{base}.py"
    package = f"{base}/__init__.py"
    if _local_path(module).is_file():
        return module
    if _local_path(package).is_file():
        return package
    return None


def _absolute_import_base(node: ast.ImportFrom, current_path: str) -> str:
    if node.level == 0:
        return node.module or ""
    package_parts = list(PurePosixPath(current_path).parent.parts)
    remove = node.level - 1
    if remove > len(package_parts):
        raise CodeUploadError(f"relative import escapes repository package: {current_path}")
    prefix = package_parts[: len(package_parts) - remove]
    if node.module:
        prefix.extend(node.module.split("."))
    return ".".join(prefix)


def _local_imports(relative_path: str, payload: bytes) -> set[str]:
    try:
        tree = ast.parse(payload, filename=relative_path)
    except SyntaxError as exc:
        raise CodeUploadError(f"cannot parse Python dependency: {relative_path}") from exc
    dependencies: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                resolved = _module_file(alias.name)
                if resolved is not None:
                    dependencies.add(resolved)
        elif isinstance(node, ast.ImportFrom):
            base = _absolute_import_base(node, relative_path)
            resolved_base = _module_file(base)
            if resolved_base is not None:
                dependencies.add(resolved_base)
            for alias in node.names:
                if alias.name == "*":
                    continue
                candidate = f"{base}.{alias.name}" if base else alias.name
                resolved = _module_file(candidate)
                if resolved is not None:
                    dependencies.add(resolved)
    return dependencies


def _package_initializers(relative_path: str) -> set[str]:
    path = PurePosixPath(relative_path)
    initializers: set[str] = set()
    parents = path.parent.parts
    for stop in range(1, len(parents) + 1):
        candidate = "/".join((*parents[:stop], "__init__.py"))
        if _local_path(candidate).is_file():
            initializers.add(candidate)
    return initializers


def entrypoints() -> tuple[str, ...]:
    selected = list(REQUIRED_ENTRYPOINTS)
    if _local_path(OPTIONAL_TRANSFORMER_ENTRYPOINT).is_file():
        selected.append(OPTIONAL_TRANSFORMER_ENTRYPOINT)
    missing = [path for path in selected if not _local_path(path).is_file()]
    if missing:
        raise CodeUploadError(f"formal Stage 2 entry point is missing: {missing}")
    return tuple(selected)


def dependency_closure(selected_entrypoints: tuple[str, ...]) -> tuple[str, ...]:
    """Return the exact repository-local Python import closure."""

    pending = list(selected_entrypoints)
    included: set[str] = set()
    while pending:
        relative = _safe_relative_path(pending.pop())
        if relative in included:
            continue
        path = _local_path(relative)
        try:
            payload = path.read_bytes()
        except OSError as exc:
            raise CodeUploadError(f"cannot read local code dependency: {relative}") from exc
        included.add(relative)
        discovered = _local_imports(relative, payload) | _package_initializers(relative)
        pending.extend(sorted(discovered - included))
    if any(
        not path.endswith(".py")
        or path.startswith("tests/")
        or path.startswith("docs/")
        or "/tests/" in path
        for path in included
    ):
        raise CodeUploadError("dependency closure contains a non-code project asset")
    return tuple(sorted(included))


def _remote_code_prefix(value: str) -> str:
    if value == "":
        return ""
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise CodeUploadError(f"unsafe remote code prefix: {value!r}")
    return path.as_posix()


def _remote_target(relative_path: str, *, remote_code_prefix: str = "") -> str:
    prefix = _remote_code_prefix(remote_code_prefix)
    base = posixpath.join(REMOTE_ROOT, prefix) if prefix else REMOTE_ROOT
    return posixpath.join(base, _safe_relative_path(relative_path))


def build_inventory(
    *, remote_code_prefix: str = ""
) -> tuple[tuple[UploadItem, ...], dict[str, Any]]:
    remote_code_prefix = _remote_code_prefix(remote_code_prefix)
    selected_entrypoints = entrypoints()
    paths = dependency_closure(selected_entrypoints)
    entrypoint_set = set(selected_entrypoints)
    items: list[UploadItem] = []
    records: list[dict[str, Any]] = []
    for relative in paths:
        payload = _local_path(relative).read_bytes()
        sha256 = hashlib.sha256(payload).hexdigest()
        role = "entrypoint" if relative in entrypoint_set else "dependency"
        item = UploadItem(relative, payload, sha256, role)
        items.append(item)
        records.append(
            {
                "bytes": item.byte_count,
                "path": relative,
                "role": role,
                "sha256": sha256,
            }
        )
    inventory = {
        "schema": INVENTORY_SCHEMA,
        "remote_root": REMOTE_ROOT,
        "remote_code_prefix": remote_code_prefix,
        "entrypoints": list(selected_entrypoints),
        "transformer_worker_included": OPTIONAL_TRANSFORMER_ENTRYPOINT in entrypoint_set,
        "file_count": len(records),
        "total_code_bytes": sum(record["bytes"] for record in records),
        "files": records,
        "tests_included": False,
        "documentation_included": False,
        "data_included": False,
    }
    inventory_payload = _canonical_json_bytes(inventory)
    items.append(
        UploadItem(
            REMOTE_CODE_INVENTORY,
            inventory_payload,
            hashlib.sha256(inventory_payload).hexdigest(),
            "inventory",
        )
    )
    return tuple(items), inventory


def verify_local_repository() -> None:
    try:
        expected = EXPECTED_LOCAL_ROOT.resolve(strict=True)
        observed = LOCAL_ROOT.resolve(strict=True)
        cwd = Path.cwd().resolve(strict=True)
    except OSError as exc:
        raise CodeUploadError("canonical local repository is unavailable") from exc
    if observed != expected or cwd != expected:
        raise CodeUploadError("cwd and uploader root must be the canonical D-drive repository")
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=LOCAL_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise CodeUploadError("git repository root could not be verified")
    try:
        git_root = Path(result.stdout.strip()).resolve(strict=True)
    except OSError as exc:
        raise CodeUploadError("git repository root is unavailable") from exc
    if git_root != expected:
        raise CodeUploadError("git repository root is not the canonical D-drive repository")


def _run(client: Any, command: str, *, timeout: int = 120) -> str:
    _stdin, stdout, stderr = client.exec_command(command, timeout=timeout)
    output = stdout.read().decode("utf-8", "replace")
    error = stderr.read().decode("utf-8", "replace")
    code = stdout.channel.recv_exit_status()
    if code != 0:
        raise CodeUploadError(f"remote command failed ({code}): {error.strip() or output.strip()}")
    return output


def _remote_sha256(client: Any, path: str) -> str:
    output = _run(client, f"sha256sum -- {shlex.quote(path)}")
    fields = output.strip().split()
    if not fields or len(fields[0]) != 64:
        raise CodeUploadError(f"remote SHA-256 output is invalid for {path}")
    return fields[0]


def _read_remote_bytes(sftp: Any, path: str, maximum: int) -> bytes:
    try:
        status = sftp.stat(path)
    except OSError as exc:
        raise CodeUploadError(f"remote workspace marker is missing: {path}") from exc
    if status.st_size > maximum:
        raise CodeUploadError("remote workspace marker is unexpectedly large")
    with sftp.open(path, "rb") as stream:
        return stream.read(maximum + 1)


def _verify_workspace(sftp: Any) -> None:
    marker_path = posixpath.join(REMOTE_ROOT, WORKSPACE_MARKER_NAME)
    expected = (json.dumps(WORKSPACE_MARKER, sort_keys=True, separators=(",", ":")) + "\n").encode()
    if _read_remote_bytes(sftp, marker_path, 4096) != expected:
        raise CodeUploadError("existing r2 workspace marker differs")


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


def _upload_one(
    sftp: Any,
    client: Any,
    item: UploadItem,
    *,
    remote_code_prefix: str = "",
) -> str:
    target = _remote_target(item.relative_path, remote_code_prefix=remote_code_prefix)
    _mkdirs(sftp, posixpath.dirname(target))
    try:
        existing = sftp.stat(target)
    except OSError:
        existing = None
    if existing is not None:
        if existing.st_size != item.byte_count or _remote_sha256(client, target) != item.sha256:
            raise CodeUploadError(f"existing remote code differs: {target}")
        return "skipped_identical"

    temporary = f"{target}.uploading-{item.sha256[:16]}"
    try:
        staged = sftp.stat(temporary)
    except OSError:
        staged = None
    offset = 0 if staged is None else staged.st_size
    if offset > item.byte_count:
        raise CodeUploadError(f"invalid resumable code upload: {temporary}")
    if offset:
        remote_prefix = (
            _run(
                client,
                f"head -c {offset} -- {shlex.quote(temporary)} | sha256sum",
            )
            .strip()
            .split()[0]
        )
        if remote_prefix != hashlib.sha256(item.payload[:offset]).hexdigest():
            raise CodeUploadError(f"resumable code prefix differs: {temporary}")
    if offset < item.byte_count:
        mode = "wx" if staged is None else "ab"
        with sftp.open(temporary, mode) as destination:
            destination.set_pipelined(True)
            source = io.BytesIO(item.payload)
            source.seek(offset)
            while chunk := source.read(1024 * 1024):
                destination.write(chunk)
            destination.flush()
    staged = sftp.stat(temporary)
    if staged.st_size != item.byte_count or _remote_sha256(client, temporary) != item.sha256:
        raise CodeUploadError(f"uploaded code differs: {temporary}")
    try:
        sftp.rename(temporary, target)
    except OSError as exc:
        raise CodeUploadError(f"exclusive code publication failed: {temporary}") from exc
    if _remote_sha256(client, target) != item.sha256:
        raise CodeUploadError(f"published code differs: {target}")
    return "uploaded"


def upload(
    items: tuple[UploadItem, ...],
    *,
    max_new_files: int | None,
    remote_code_prefix: str = "",
) -> dict[str, Any]:
    remote_code_prefix = _remote_code_prefix(remote_code_prefix)
    try:
        import paramiko
    except ImportError as exc:  # pragma: no cover - transport runtime only
        raise CodeUploadError("Paramiko is required by the transport runtime") from exc
    gateway_password = os.environ.get("GPU2_PASSWORD")
    hpc_password = os.environ.get("HPC_PASSWORD")
    if not gateway_password or not hpc_password:
        raise CodeUploadError("GPU2_PASSWORD and HPC_PASSWORD must be set")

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
                _verify_workspace(sftp)
                statuses: list[dict[str, str]] = []
                uploaded_count = 0
                for item in items:
                    target = _remote_target(
                        item.relative_path,
                        remote_code_prefix=remote_code_prefix,
                    )
                    try:
                        sftp.stat(target)
                    except OSError:
                        target_exists = False
                    else:
                        target_exists = True
                    if (
                        not target_exists
                        and max_new_files is not None
                        and uploaded_count >= max_new_files
                    ):
                        status = "deferred_missing"
                    else:
                        status = _upload_one(
                            sftp,
                            hpc,
                            item,
                            remote_code_prefix=remote_code_prefix,
                        )
                        uploaded_count += status == "uploaded"
                    statuses.append({"path": item.relative_path, "status": status})
            finally:
                sftp.close()
        finally:
            hpc.close()
    finally:
        gateway.close()
    return {
        "uploaded": sum(record["status"] == "uploaded" for record in statuses),
        "skipped_identical": sum(record["status"] == "skipped_identical" for record in statuses),
        "deferred_missing": sum(record["status"] == "deferred_missing" for record in statuses),
        "files": statuses,
    }


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upload", action="store_true")
    parser.add_argument("--max-new-files", type=int)
    parser.add_argument(
        "--remote-code-prefix",
        default="",
        help="optional new repository-relative code snapshot directory in the remote workspace",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    try:
        verify_local_repository()
        remote_code_prefix = _remote_code_prefix(args.remote_code_prefix)
        items, inventory = build_inventory(remote_code_prefix=remote_code_prefix)
        if args.max_new_files is not None and args.max_new_files <= 0:
            raise CodeUploadError("--max-new-files must be positive")
        result: dict[str, Any] = {
            "event": "stage2_pems_formal_code_upload_plan",
            "upload_requested": bool(args.upload),
            "remote_root": REMOTE_ROOT,
            "remote_code_prefix": remote_code_prefix,
            "code_inventory_path": posixpath.join(remote_code_prefix, REMOTE_CODE_INVENTORY),
            "code_inventory_bytes": items[-1].byte_count,
            "code_inventory_sha256": items[-1].sha256,
            "upload_object_count": len(items),
            "total_upload_bytes": sum(item.byte_count for item in items),
            "entrypoint_count": sum(item.role == "entrypoint" for item in items),
            "dependency_count": sum(item.role == "dependency" for item in items),
            **inventory,
        }
        if args.upload:
            result.update(
                upload(
                    items,
                    max_new_files=args.max_new_files,
                    remote_code_prefix=remote_code_prefix,
                )
            )
            result["event"] = "stage2_pems_formal_code_uploaded"
        print(json.dumps(result, ensure_ascii=False, sort_keys=True), flush=True)
        return 0
    except (EOFError, OSError, CodeUploadError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}), file=sys.stderr, flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
