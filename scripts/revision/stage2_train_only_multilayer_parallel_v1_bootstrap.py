"""Sealed isolated bootstrap for Stage-2 parallel target-shard execution.

Run this file only with a reviewed Python executable and ``-I -B -S``.  It
verifies its own bytes, the worker/coordinator bytes, the configuration, the
complete hashed RECORD inventories of the selected scientific runtime, native
NumPy/SciPy/sklearn and BLAS/OpenMP binaries, and module origins before it
executes the reviewed worker bytes in memory.  The formal HPC profile remains
fail-closed until its identities have been collected and independently reviewed.
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import json
import os
import stat
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

SCRIPT_RELATIVE = "scripts/revision/stage2_train_only_multilayer_parallel_v1.py"
CONFIG_CONTRACT = "stage2_train_only_multilayer_parallel_config_v1"
FORBIDDEN_PRELOAD_ROOTS = {
    "numpy",
    "scipy",
    "sklearn",
    "joblib",
    "threadpoolctl",
    "sitecustomize",
    "usercustomize",
}
THREAD_ENV = {
    "OMP_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
}


class BootstrapError(RuntimeError):
    """The isolated runtime trust chain could not be established."""


def stable_bytes(path: Path) -> bytes:
    absolute = path.absolute()
    try:
        before = os.lstat(absolute)
    except OSError as exc:
        raise BootstrapError("required bootstrap object is absent") from exc
    if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
        raise BootstrapError("required bootstrap object is not a regular non-link file")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(absolute, flags)
    chunks: list[bytes] = []
    try:
        opened = os.fstat(descriptor)
        identity = (before.st_dev, before.st_ino, before.st_size)
        if (
            not stat.S_ISREG(opened.st_mode)
            or (opened.st_dev, opened.st_ino, opened.st_size) != identity
        ):
            raise BootstrapError("bootstrap object changed before read")
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        after = os.fstat(descriptor)
        final = os.lstat(absolute)
    finally:
        os.close(descriptor)
    payload = b"".join(chunks)
    if (
        stat.S_ISLNK(final.st_mode)
        or not stat.S_ISREG(final.st_mode)
        or (after.st_dev, after.st_ino, after.st_size) != identity
        or (final.st_dev, final.st_ino, final.st_size) != identity
        or len(payload) != before.st_size
    ):
        raise BootstrapError("bootstrap object changed during read")
    return payload


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def require_sha(value: object, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise BootstrapError(f"{label} is not a lowercase SHA-256")
    return value


def exact_mapping(value: object, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise BootstrapError(f"{label} is not a string-keyed mapping")
    return value


def verify_isolated_startup() -> None:
    if not sys.flags.isolated or not sys.flags.no_site or not sys.flags.dont_write_bytecode:
        raise BootstrapError("bootstrap requires Python -I -B -S")
    polluted = sorted(
        name for name in sys.modules if name.split(".", 1)[0] in FORBIDDEN_PRELOAD_ROOTS
    )
    if polluted:
        raise BootstrapError("scientific or customization module was preloaded")
    for key in os.environ:
        upper = key.upper()
        if upper == "PYTHONHOME" and Path(os.environ[key]).resolve(strict=True) == Path(
            sys.base_prefix
        ).resolve(strict=True):
            continue
        if upper.startswith("PYTHON") or upper in {"VIRTUAL_ENV", "CONDA_PREFIX"}:
            raise BootstrapError("Python path/environment injection variable is present")


def sanitize_environment() -> None:
    permitted = {
        "COMSPEC",
        "HOME",
        "LANG",
        "LC_ALL",
        "NUMBER_OF_PROCESSORS",
        "PATH",
        "PATHEXT",
        "PROCESSOR_ARCHITECTURE",
        "SYSTEMROOT",
        "TEMP",
        "TMP",
        "WINDIR",
    }
    retained = {key: value for key, value in os.environ.items() if key.upper() in permitted}
    retained.update(THREAD_ENV)
    os.environ.clear()
    os.environ.update(retained)


def _within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def verify_record_closure(site_packages: Path, name: str, pin: Mapping[str, Any]) -> None:
    dist_name = name.replace("-", "_")
    record_path = site_packages / f"{dist_name}-{pin['version']}.dist-info" / "RECORD"
    record_payload = stable_bytes(record_path)
    if sha256_bytes(record_payload) != require_sha(pin["record_sha256"], f"{name} RECORD"):
        raise BootstrapError("distribution RECORD identity differs")
    environment_root = site_packages.parents[1].resolve(strict=True)
    try:
        rows = list(csv.reader(io.StringIO(record_payload.decode("utf-8"), newline="")))
    except (UnicodeDecodeError, csv.Error) as exc:
        raise BootstrapError("distribution RECORD is invalid") from exc
    if not rows:
        raise BootstrapError("distribution RECORD is empty")
    for row in rows:
        if len(row) != 3 or not row[0]:
            raise BootstrapError("distribution RECORD row is invalid")
        candidate = (site_packages / Path(row[0])).resolve(strict=True)
        if not _within(candidate, environment_root):
            raise BootstrapError("distribution RECORD escapes the reviewed environment")
        if not row[1]:
            if candidate != record_path.resolve(strict=True):
                raise BootstrapError("only RECORD itself may omit a file hash")
            continue
        try:
            algorithm, encoded = row[1].split("=", 1)
        except ValueError as exc:
            raise BootstrapError("distribution RECORD hash is malformed") from exc
        if algorithm != "sha256":
            raise BootstrapError("distribution RECORD contains a non-SHA256 entry")
        expected = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).hex()
        payload = stable_bytes(candidate)
        if sha256_bytes(payload) != expected or int(row[2]) != len(payload):
            raise BootstrapError("distribution file differs from its RECORD closure")


def verify_profile(config: Mapping[str, Any], profile_name: str) -> Mapping[str, Any]:
    profiles = exact_mapping(config.get("runtime_profiles"), "runtime profiles")
    if profile_name not in profiles:
        raise BootstrapError("runtime profile is unknown")
    profile = exact_mapping(profiles[profile_name], "runtime profile")
    if profile.get("collected") is not True:
        raise BootstrapError("selected runtime profile is uncollected and blocked")
    executable = Path(str(profile["python_executable"])).resolve(strict=True)
    if Path(sys.executable).resolve(strict=True) != executable:
        raise BootstrapError("interpreter path differs from the reviewed profile")
    if sha256_bytes(stable_bytes(executable)) != require_sha(
        profile["python_executable_sha256"], "interpreter SHA-256"
    ):
        raise BootstrapError("interpreter bytes differ from the reviewed profile")
    if ".".join(map(str, sys.version_info[:3])) != profile["python"]:
        raise BootstrapError("interpreter version differs from the reviewed profile")
    site_packages = Path(str(profile["site_packages"])).resolve(strict=True)
    if site_packages.is_symlink() or not site_packages.is_dir():
        raise BootstrapError("site-packages root is not a canonical directory")
    distributions = exact_mapping(profile["distributions"], "distribution closure")
    for name, pin in sorted(distributions.items()):
        verify_record_closure(site_packages, name, exact_mapping(pin, "distribution pin"))
    native = exact_mapping(profile["native_runtime_files"], "native runtime closure")
    for relative, expected in sorted(native.items()):
        path = (site_packages / relative).resolve(strict=True)
        if not _within(path, site_packages):
            raise BootstrapError("native runtime object escapes site-packages")
        if sha256_bytes(stable_bytes(path)) != require_sha(expected, "native runtime SHA"):
            raise BootstrapError("native runtime object identity differs")
    sys.path[:] = [str(site_packages)] + [
        item for item in sys.path if "site-packages" not in item.lower()
    ]
    import importlib.metadata

    for name, pin in sorted(distributions.items()):
        if importlib.metadata.version(name) != pin["version"]:
            raise BootstrapError("distribution version differs after path activation")
    import joblib
    import numpy
    import scipy
    import sklearn
    import threadpoolctl

    modules = {
        "joblib": joblib,
        "numpy": numpy,
        "scipy": scipy,
        "sklearn": sklearn,
        "threadpoolctl": threadpoolctl,
    }
    for module in modules.values():
        origin = Path(module.__file__).resolve(strict=True)
        if not _within(origin, site_packages):
            raise BootstrapError("scientific module origin escapes reviewed site-packages")
    expected_native = {
        str((site_packages / relative).resolve(strict=True)): digest
        for relative, digest in native.items()
    }
    for info in threadpoolctl.threadpool_info():
        origin = str(Path(info["filepath"]).resolve(strict=True))
        if origin not in expected_native:
            raise BootstrapError("loaded BLAS/OpenMP runtime is outside native closure")
        if sha256_bytes(stable_bytes(Path(origin))) != expected_native[origin]:
            raise BootstrapError("loaded BLAS/OpenMP runtime bytes differ")
        if info.get("num_threads") != 1:
            raise BootstrapError("loaded BLAS/OpenMP runtime is not single-threaded")
    return profile


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-bootstrap-sha256", required=True)
    parser.add_argument("--expected-script-sha256", required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--expected-config-sha256", required=True)
    parser.add_argument(
        "--runtime-profile",
        choices=("local_synthetic_review", "hpc_formal"),
        required=True,
    )
    parser.add_argument("script_args", nargs=argparse.REMAINDER)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    verify_isolated_startup()
    bootstrap_path = Path(__file__).absolute()
    repo_root = bootstrap_path.parents[2]
    bootstrap_payload = stable_bytes(bootstrap_path)
    bootstrap_sha = sha256_bytes(bootstrap_payload)
    if bootstrap_sha != require_sha(args.expected_bootstrap_sha256, "bootstrap SHA-256"):
        raise BootstrapError("bootstrap SHA-256 differs")
    config_payload = stable_bytes(args.config)
    config_sha = sha256_bytes(config_payload)
    if config_sha != require_sha(args.expected_config_sha256, "config SHA-256"):
        raise BootstrapError("config SHA-256 differs")
    try:
        config = json.loads(config_payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BootstrapError("config is invalid JSON") from exc
    if config.get("contract") != CONFIG_CONTRACT:
        raise BootstrapError("config contract differs")
    sanitize_environment()
    profile = verify_profile(config, args.runtime_profile)
    script_path = repo_root / SCRIPT_RELATIVE
    script_payload = stable_bytes(script_path)
    script_sha = sha256_bytes(script_payload)
    if script_sha != require_sha(args.expected_script_sha256, "parallel script SHA-256"):
        raise BootstrapError("parallel script SHA-256 differs")
    attestation = {
        "contract": "stage2_parallel_sealed_bootstrap_attestation_v1",
        "bootstrap_sha256": bootstrap_sha,
        "parallel_script_sha256": script_sha,
        "config_sha256": config_sha,
        "runtime_profile": args.runtime_profile,
        "python_executable_sha256": profile["python_executable_sha256"],
        "distribution_record_sha256": {
            name: pin["record_sha256"] for name, pin in sorted(profile["distributions"].items())
        },
        "native_runtime_files": dict(sorted(profile["native_runtime_files"].items())),
    }
    namespace = {
        "__name__": "__main__",
        "__file__": str(script_path),
        "__package__": "",
        "SEALED_BOOTSTRAP_ATTESTATION": attestation,
    }
    script_args = list(args.script_args)
    if script_args[:1] == ["--"]:
        script_args = script_args[1:]
    sys.argv = [str(script_path), "--runtime-profile", args.runtime_profile, *script_args]
    code = compile(script_payload, str(script_path), "exec", dont_inherit=True, optimize=0)
    exec(code, namespace)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BootstrapError as exc:
        sys.stderr.write(f"ERROR BLOCKED: {exc}\n")
        raise SystemExit(2) from None
    except Exception as exc:
        sys.stderr.write(f"ERROR BLOCKED: unclassified {type(exc).__name__}\n")
        raise SystemExit(2) from None
