"""Pull hash-pinned HPC files through GPU2 without overwriting local files.

Every transfer is declared by an absolute remote path, a repository-relative
local path, an expected SHA-256 digest, and optionally an expected byte count.
For batches, pass one or more CSV manifests with these columns::

    remote_path,local_path,expected_sha256,expected_bytes

The script validates the complete local plan before connecting.  It downloads
only to uniquely named temporary files created by this process, verifies their
content, and installs them with an exclusive hard-link operation.  It never
replaces an existing destination.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import os
import re
import stat
import sys
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence
    from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
TEMP_PREFIX = ".pull_hpc_files_nonoverwriting."
WINDOWS_DEVICE_NAMES = frozenset(
    {"aux", "con", "nul", "prn"}
    | {f"com{index}" for index in range(1, 10)}
    | {f"lpt{index}" for index in range(1, 10)}
)


def is_windows_reserved_part(part: str) -> bool:
    stripped = part.rstrip(" .")
    stem = stripped.split(".", 1)[0].casefold()
    return not stripped or stripped != part or stem in WINDOWS_DEVICE_NAMES


class PullSafetyError(RuntimeError):
    """Raised when a transfer cannot proceed without weakening safety."""


@dataclass(frozen=True)
class PullSpec:
    remote_path: str
    local_rel: str
    local_path: Path
    expected_sha256: str
    expected_bytes: int | None
    origin: str


def normalize_sha256(value: str, *, origin: str) -> str:
    digest = value.strip().lower()
    if not SHA256_RE.fullmatch(digest):
        raise PullSafetyError(f"{origin}: expected_sha256 must contain exactly 64 hex digits")
    return digest


def parse_expected_bytes(value: object, *, origin: str) -> int | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        result = int(str(value).strip())
    except ValueError as exc:
        raise PullSafetyError(f"{origin}: expected_bytes must be a non-negative integer") from exc
    if result < 0:
        raise PullSafetyError(f"{origin}: expected_bytes must be a non-negative integer")
    return result


def normalize_remote_path(value: str, *, origin: str) -> str:
    raw = value.strip()
    if not raw or "\x00" in raw:
        raise PullSafetyError(f"{origin}: remote_path is empty or contains a null byte")
    path = PurePosixPath(raw)
    if not path.is_absolute():
        raise PullSafetyError(f"{origin}: remote_path must be absolute: {raw!r}")
    if ".." in path.parts:
        raise PullSafetyError(f"{origin}: remote_path must not contain '..': {raw!r}")
    return str(path)


def resolve_local_target(repo_root: Path, value: str, *, origin: str) -> tuple[str, Path]:
    raw = value.strip()
    if not raw or "\x00" in raw:
        raise PullSafetyError(f"{origin}: local_path is empty or contains a null byte")

    posix_view = PurePosixPath(raw.replace("\\", "/"))
    windows_view = PureWindowsPath(raw)
    if posix_view.is_absolute() or windows_view.is_absolute() or windows_view.drive:
        raise PullSafetyError(f"{origin}: local_path must be repository-relative: {raw!r}")
    if ".." in posix_view.parts or ".." in windows_view.parts:
        raise PullSafetyError(f"{origin}: local_path must not contain '..': {raw!r}")

    clean_parts = tuple(part for part in posix_view.parts if part not in {"", "."})
    if not clean_parts:
        raise PullSafetyError(f"{origin}: local_path must identify a file below the repository")
    if any(
        ":" in part or is_windows_reserved_part(part) for part in clean_parts
    ):
        raise PullSafetyError(
            f"{origin}: local_path contains a reserved name or alternate stream: {raw!r}"
        )

    repo_resolved = repo_root.resolve(strict=True)
    target = (repo_resolved / Path(*clean_parts)).resolve(strict=False)
    try:
        target.relative_to(repo_resolved)
    except ValueError as exc:
        raise PullSafetyError(f"{origin}: local_path escapes the repository: {raw!r}") from exc
    if target == repo_resolved:
        raise PullSafetyError(f"{origin}: local_path must not be the repository root")
    return "/".join(clean_parts), target


def make_spec(
    *,
    remote_path: str,
    local_path: str,
    expected_sha256: str,
    expected_bytes: object,
    repo_root: Path,
    origin: str,
) -> PullSpec:
    local_rel, target = resolve_local_target(repo_root, local_path, origin=origin)
    return PullSpec(
        remote_path=normalize_remote_path(remote_path, origin=origin),
        local_rel=local_rel,
        local_path=target,
        expected_sha256=normalize_sha256(expected_sha256, origin=origin),
        expected_bytes=parse_expected_bytes(expected_bytes, origin=origin),
        origin=origin,
    )


def read_manifest(path: Path, repo_root: Path) -> list[PullSpec]:
    manifest = path.resolve(strict=True)
    with manifest.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required = {"remote_path", "local_path", "expected_sha256"}
        fields = set(reader.fieldnames or [])
        missing = sorted(required.difference(fields))
        if missing:
            raise PullSafetyError(f"{manifest}: missing manifest columns: {', '.join(missing)}")
        specs = []
        for line_number, row in enumerate(reader, start=2):
            origin = f"{manifest}:{line_number}"
            specs.append(
                make_spec(
                    remote_path=row.get("remote_path", ""),
                    local_path=row.get("local_path", ""),
                    expected_sha256=row.get("expected_sha256", ""),
                    expected_bytes=row.get("expected_bytes"),
                    repo_root=repo_root,
                    origin=origin,
                )
            )
    return specs


def deduplicate_specs(specs: Sequence[PullSpec]) -> list[PullSpec]:
    unique: list[PullSpec] = []
    by_target: dict[str, PullSpec] = {}
    for spec in specs:
        key = os.path.normcase(str(spec.local_path))
        previous = by_target.get(key)
        if previous is None:
            by_target[key] = spec
            unique.append(spec)
            continue
        same_declaration = (
            previous.remote_path == spec.remote_path
            and previous.expected_sha256 == spec.expected_sha256
            and previous.expected_bytes == spec.expected_bytes
        )
        if not same_declaration:
            raise PullSafetyError(
                f"conflicting declarations for {spec.local_rel!r}: "
                f"{previous.origin} and {spec.origin}"
            )
    return unique


def sha256_and_size(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def local_target_state(spec: PullSpec) -> str:
    try:
        attrs = spec.local_path.lstat()
    except FileNotFoundError:
        return "missing"
    if not stat.S_ISREG(attrs.st_mode):
        raise PullSafetyError(f"destination exists but is not a regular file: {spec.local_path}")
    if spec.expected_bytes is not None and attrs.st_size != spec.expected_bytes:
        raise PullSafetyError(
            f"destination byte conflict for {spec.local_rel}: "
            f"expected {spec.expected_bytes}, found {attrs.st_size}"
        )
    digest, observed_bytes = sha256_and_size(spec.local_path)
    if digest != spec.expected_sha256:
        raise PullSafetyError(
            f"destination hash conflict for {spec.local_rel}: "
            f"expected {spec.expected_sha256}, found {digest} ({observed_bytes} bytes)"
        )
    return "matching"


def ensure_parent_below_repo(target: Path, repo_root: Path) -> None:
    repo_resolved = repo_root.resolve(strict=True)
    parent_resolved = target.parent.resolve(strict=True)
    try:
        parent_resolved.relative_to(repo_resolved)
    except ValueError as exc:
        raise PullSafetyError(
            f"destination parent escapes the repository: {target.parent}"
        ) from exc


def create_owned_temp(target: Path, repo_root: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    ensure_parent_below_repo(target, repo_root)
    temp = target.parent / f"{TEMP_PREFIX}{os.getpid()}.{uuid.uuid4().hex}.part"
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    descriptor = os.open(temp, flags, 0o600)
    os.close(descriptor)
    return temp


def verify_download(temp: Path, spec: PullSpec, remote_bytes: int) -> None:
    try:
        attrs = temp.lstat()
    except FileNotFoundError as exc:
        raise PullSafetyError(f"temporary download disappeared: {temp}") from exc
    if not stat.S_ISREG(attrs.st_mode):
        raise PullSafetyError(f"temporary download is not a regular file: {temp}")
    digest, observed_bytes = sha256_and_size(temp)
    if observed_bytes != remote_bytes:
        raise PullSafetyError(
            f"downloaded byte count differs from remote stat for {spec.remote_path}: "
            f"remote {remote_bytes}, downloaded {observed_bytes}"
        )
    if spec.expected_bytes is not None and observed_bytes != spec.expected_bytes:
        raise PullSafetyError(
            f"downloaded byte mismatch for {spec.remote_path}: "
            f"expected {spec.expected_bytes}, downloaded {observed_bytes}"
        )
    if digest != spec.expected_sha256:
        raise PullSafetyError(
            f"downloaded hash mismatch for {spec.remote_path}: "
            f"expected {spec.expected_sha256}, downloaded {digest}"
        )


def install_exclusively(temp: Path, spec: PullSpec, repo_root: Path) -> str:
    ensure_parent_below_repo(spec.local_path, repo_root)
    try:
        os.link(temp, spec.local_path)
    except FileExistsError:
        state = local_target_state(spec)
        if state != "matching":
            raise PullSafetyError(f"destination race for {spec.local_rel}") from None
        return "skip-race-matching"
    except OSError as exc:
        raise PullSafetyError(
            f"exclusive hard-link install failed for {spec.local_rel}; "
            "no overwrite fallback is permitted"
        ) from exc
    return "installed"


@contextmanager
def connect_hpc_via_gpu2(args: argparse.Namespace) -> Iterator[Any]:
    # Import lazily so --help and --validate-only work without Paramiko installed.
    from deploy_stage2_masked_st_transformer_unified_to_hpc import (
        connect_client,
        env_secret,
    )

    gateway = None
    hpc = None
    channel = None
    try:
        gateway = connect_client(
            args.gateway_host,
            args.gateway_port,
            args.gateway_user,
            env_secret(args.gateway_password_env),
        )
        transport = gateway.get_transport()
        if transport is None or not transport.is_active():
            raise PullSafetyError("GPU2 gateway transport is not active")
        channel = transport.open_channel(
            "direct-tcpip",
            (args.hpc_host, args.hpc_port),
            ("127.0.0.1", 0),
        )
        hpc = connect_client(
            args.hpc_host,
            args.hpc_port,
            args.hpc_user,
            env_secret(args.hpc_password_env),
            sock=channel,
        )
        yield hpc
    finally:
        if hpc is not None:
            hpc.close()
        elif channel is not None:
            channel.close()
        if gateway is not None:
            gateway.close()


def remote_preflight(sftp: Any, specs: Sequence[PullSpec]) -> dict[str, tuple[int, int]]:
    observations: dict[str, tuple[int, int]] = {}
    for spec in specs:
        try:
            attrs = sftp.lstat(spec.remote_path)
        except OSError as exc:
            raise PullSafetyError(f"remote source is unavailable: {spec.remote_path}") from exc
        if not stat.S_ISREG(attrs.st_mode):
            raise PullSafetyError(f"remote source is not a regular file: {spec.remote_path}")
        remote_bytes = int(attrs.st_size)
        if spec.expected_bytes is not None and remote_bytes != spec.expected_bytes:
            raise PullSafetyError(
                f"remote byte mismatch for {spec.remote_path}: "
                f"expected {spec.expected_bytes}, found {remote_bytes}"
            )
        observations[spec.remote_path] = (remote_bytes, int(attrs.st_mtime))
    return observations


def pull_pending(
    sftp: Any,
    specs: Sequence[PullSpec],
    remote_stats: dict[str, tuple[int, int]],
    repo_root: Path,
) -> None:
    owned_temps: set[Path] = set()
    try:
        for spec in specs:
            state = local_target_state(spec)
            if state == "matching":
                print(f"SKIP matching destination created during preflight: {spec.local_rel}")
                continue

            temp = create_owned_temp(spec.local_path, repo_root)
            owned_temps.add(temp)
            remote_bytes, remote_mtime = remote_stats[spec.remote_path]
            try:
                sftp.get(spec.remote_path, str(temp))
                verify_download(temp, spec, remote_bytes)
                after = sftp.lstat(spec.remote_path)
                if int(after.st_size) != remote_bytes or int(after.st_mtime) != remote_mtime:
                    raise PullSafetyError(
                        f"remote source changed during transfer: {spec.remote_path}"
                    )
                result = install_exclusively(temp, spec, repo_root)
                print(
                    f"{result.upper()} {spec.local_rel} "
                    f"bytes={remote_bytes} sha256={spec.expected_sha256}"
                )
            finally:
                try:
                    temp.unlink(missing_ok=True)
                finally:
                    owned_temps.discard(temp)
    finally:
        for temp in owned_temps:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                print(f"WARNING could not remove owned temporary file: {temp}", file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest",
        action="append",
        type=Path,
        default=[],
        help=(
            "CSV manifest; repeatable. Required columns: remote_path, local_path, "
            "expected_sha256; expected_bytes is optional."
        ),
    )
    parser.add_argument("--remote-path", help="Absolute HPC path for one direct item.")
    parser.add_argument("--local-path", help="Repository-relative destination for one item.")
    parser.add_argument("--expected-sha256", help="Expected SHA-256 for one direct item.")
    parser.add_argument("--expected-bytes", help="Optional expected byte count for one item.")
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate declarations and local destinations without connecting or downloading.",
    )
    parser.add_argument("--gateway-host", default="tf290q6n.zjz-service.cn")
    parser.add_argument("--gateway-port", type=int, default=23035)
    parser.add_argument("--gateway-user", default="erzhu419")
    parser.add_argument("--gateway-password-env", default="GPU2_PASSWORD")
    parser.add_argument("--hpc-host", default="202.197.46.16")
    parser.add_argument("--hpc-port", type=int, default=22)
    parser.add_argument("--hpc-user", default="zhengliang01")
    parser.add_argument("--hpc-password-env", default="HPC_PASSWORD")
    return parser


def collect_specs(args: argparse.Namespace, parser: argparse.ArgumentParser) -> list[PullSpec]:
    specs: list[PullSpec] = []
    for manifest in args.manifest:
        specs.extend(read_manifest(manifest, REPO_ROOT))

    direct_values = (args.remote_path, args.local_path, args.expected_sha256)
    if any(value is not None for value in direct_values) or args.expected_bytes is not None:
        if not all(value is not None for value in direct_values):
            parser.error("direct mode requires --remote-path, --local-path, and --expected-sha256")
        specs.append(
            make_spec(
                remote_path=args.remote_path,
                local_path=args.local_path,
                expected_sha256=args.expected_sha256,
                expected_bytes=args.expected_bytes,
                repo_root=REPO_ROOT,
                origin="direct command-line item",
            )
        )
    if not specs:
        parser.error("provide --manifest or a direct item")
    return deduplicate_specs(specs)


def run(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    specs = collect_specs(args, parser)
    pending: list[PullSpec] = []
    for spec in specs:
        state = local_target_state(spec)
        if state == "matching":
            print(f"SKIP matching destination: {spec.local_rel}")
        else:
            pending.append(spec)
            print(f"PLAN missing destination: {spec.local_rel} <- {spec.remote_path}")

    print(f"validated items={len(specs)} pending={len(pending)}")
    if args.validate_only or not pending:
        if args.validate_only:
            print("validation only; no network connection was opened")
        return 0

    with connect_hpc_via_gpu2(args) as hpc:
        sftp = hpc.open_sftp()
        try:
            remote_stats = remote_preflight(sftp, pending)
            pull_pending(sftp, pending, remote_stats, REPO_ROOT)
        finally:
            sftp.close()
    return 0


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return run(args, parser)
    except PullSafetyError as exc:
        print(f"FAIL-CLOSED: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("FAIL-CLOSED: interrupted", file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"FAIL-CLOSED: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
