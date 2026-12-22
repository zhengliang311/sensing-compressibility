"""Isolated, byte-sealed launcher for the Stage 1 v5 control plane.

The caller pins both this leaf and the selected payload.  Before executing the
payload, this program verifies and write/delete-seals its complete project
source closure, seals the independently reviewed Paramiko distribution through
the fixed Stage 2 uploader trust root, and installs only an in-memory
``env_secret`` helper.  It must be run by the fixed controller with ``-I -B -S``.
"""

# ruff: noqa: E501

from __future__ import annotations

import argparse
import ast
import hashlib
import os
import stat
import sys
import types
from pathlib import Path

ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
REVISION = ROOT / "scripts/revision"
CONTROLLER_PYTHON = Path(r"D:\miniconda3\python.exe")
CONTROLLER_PYTHON_SHA256 = "f77193cf0405ab440c39324bdb2f8864596321c1df888adbbe357f3d760f4716"
UPLOADER = REVISION / "upload_stage2_pems_raw_boundary_to_hpc.py"
UPLOADER_SHA256 = "82e36cf0428117b222735e41e1423f64c1ebe9945fd09038b8aed3c15ae8be54"
HELPER_NAME = "deploy_stage2_masked_st_transformer_unified_to_hpc"

PROJECT_CLOSURE = {
    "collect_stage1_v10k_parallel_evidence_v1.py": "21ee873a52a70e4191e9fac706556962af4b3467aaab6577e4b37f0762f3f606",
    "collect_stage1_v10k_parallel_evidence_v2.py": "844a36d637274caa88652324055996f4f481f5e050430fd60a16c3f22ebe1134",
    "run_stage1_v10k_parallel_batch_v3.py": "284948c1a3d540bd76511c8ee0072f698fd4f692b325ee8dcbe46a787399d0dd",
    "run_stage1_v10k_parallel_batch_v4.py": "4502adfc8225054dd01edf3ff4433ebba6d68140d39770d1eeaf5437638ed0da",
    "dispatch_stage1_v10k_parallel_v3_via_gpu2.py": "d6a145b9df56bab72171dceb1db9dcd105f1a82ea1a74e9d1556daffe2371ce3",
    "dispatch_stage1_v10k_parallel_v4_via_gpu2.py": "d38ff6c0c2f3f62bcf5b668b14a3cc3bdc81b98870a9e27f9a69444efaa9cf3c",
    "stage1_v10k_parallel_v5_contract.py": "cf7238b17eccb59bf0648d3c3540cc993077644817c675c471308f8c54037863",
    "stage1_v10k_parallel_runner_v5.py": "3d0397f29421bbef4f86abc5837215ee61fc0c0525e51086ddeeba804aae7308",
    "deploy_stage2_masked_st_transformer_unified_to_hpc.py": "e5f61671a231c11fb3e2513a7c7cc17a8b656532ce3fa7cf44cf30223fa617bc",
}


class BootstrapError(RuntimeError):
    """The isolated local trust closure is not exact."""


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
    except ValueError:
        return False
    return True


def _verify_controller_runtime() -> tuple[str, ...]:
    """Pin the interpreter and import path before any project payload runs."""

    executable = Path(sys.executable).resolve(strict=True)
    expected = CONTROLLER_PYTHON.resolve(strict=True)
    if os.path.normcase(str(executable)) != os.path.normcase(str(expected)):
        raise BootstrapError("controller interpreter path differs")
    if hashlib.sha256(executable.read_bytes()).hexdigest() != CONTROLLER_PYTHON_SHA256:
        raise BootstrapError("controller interpreter fingerprint differs")
    if not (
        sys.flags.isolated == 1 and sys.flags.no_site == 1 and sys.flags.dont_write_bytecode == 1
    ):
        raise BootstrapError("controller requires -I -B -S")
    if "sitecustomize" in sys.modules or "usercustomize" in sys.modules:
        raise BootstrapError("controller customization module is already loaded")
    controller_root = CONTROLLER_PYTHON.parent.resolve(strict=True)
    repository = ROOT.resolve(strict=True)
    cleaned: list[str] = []
    for entry in sys.path:
        if entry in {"", "."}:
            raise BootstrapError("controller import path contains the current directory")
        resolved = Path(entry).resolve(strict=False)
        if _inside(resolved, repository):
            raise BootstrapError("controller import path contains the repository")
        if not _inside(resolved, controller_root):
            raise BootstrapError("controller import path escapes the fixed runtime")
        if "site-packages" in {part.casefold() for part in resolved.parts}:
            raise BootstrapError("controller import path contains site-packages")
        cleaned.append(str(resolved))
    sys.path[:] = cleaned
    return tuple(cleaned)


def _sha(value: str, label: str) -> str:
    if len(value) != 64 or any(char not in "0123456789abcdef" for char in value):
        raise BootstrapError(f"{label} is not a canonical SHA-256")
    return value


def _stable_bytes(path: Path, expected: str) -> bytes:
    _sha(expected, "expected fingerprint")
    if path.is_symlink():
        raise BootstrapError("project dependency is a symlink")
    resolved = path.resolve(strict=True)
    if os.path.normcase(str(resolved)) != os.path.normcase(str(Path(os.path.abspath(path)))):
        raise BootstrapError("project dependency traverses a symlink")
    resolved.relative_to(REVISION.resolve(strict=True))
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(resolved, flags)
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise BootstrapError("project dependency is not a regular file")
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    final = os.lstat(resolved)
    identity = (before.st_dev, before.st_ino, before.st_size)
    payload = b"".join(chunks)
    if (
        (after.st_dev, after.st_ino, after.st_size) != identity
        or (final.st_dev, final.st_ino, final.st_size) != identity
        or len(payload) != before.st_size
        or hashlib.sha256(payload).hexdigest() != expected
    ):
        raise BootstrapError("project dependency identity differs")
    return payload


def _module_from_bytes(name: str, path: Path, payload: bytes) -> types.ModuleType:
    module = types.ModuleType(name)
    module.__file__ = str(path)
    module.__package__ = ""
    sys.modules[name] = module
    exec(compile(payload, str(path), "exec", dont_inherit=True), module.__dict__)
    return module


def _literal(source: bytes, name: str) -> str:
    tree = ast.parse(source)
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == name
        ):
            value = ast.literal_eval(node.value)
            if isinstance(value, str):
                return value
    raise BootstrapError(f"reviewed payload lacks {name}")


def _parse(argv: list[str] | None = None) -> tuple[argparse.Namespace, list[str]]:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-bootstrap-sha256", required=True)
    parser.add_argument("--payload", type=Path, required=True)
    parser.add_argument("--expected-payload-sha256", required=True)
    parser.add_argument("payload_args", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    remainder = list(args.payload_args)
    if remainder[:1] == ["--"]:
        remainder.pop(0)
    return args, remainder


def main(argv: list[str] | None = None) -> int:
    handles: list[int] = []
    try:
        args, payload_args = _parse(argv)
        allowed_sys_path = _verify_controller_runtime()
        if Path.cwd().resolve(strict=True) != ROOT.resolve(strict=True):
            raise BootstrapError("current directory is not the canonical repository")
        injected_self = globals().get("__stage1_bootstrap_payload_sha256__")
        if injected_self is None:
            _stable_bytes(Path(__file__), args.expected_bootstrap_sha256)
        elif injected_self != args.expected_bootstrap_sha256:
            raise BootstrapError("in-memory bootstrap fingerprint differs")
        payload_path = args.payload.resolve(strict=True)
        payload_path.relative_to(REVISION.resolve(strict=True))
        payload = _stable_bytes(payload_path, args.expected_payload_sha256)
        uploader_bytes = _stable_bytes(UPLOADER, UPLOADER_SHA256)
        closure = {
            REVISION / name: _stable_bytes(REVISION / name, digest)
            for name, digest in PROJECT_CLOSURE.items()
        }
        if payload_path.name == "collect_stage1_v10k_parallel_evidence_v3.py":
            coordinator_hash = _sha(_literal(payload, "COORDINATOR_SHA256"), "coordinator")
            coordinator_path = REVISION / "run_stage1_v10k_parallel_batch_v5.py"
            coordinator_bytes = _stable_bytes(coordinator_path, coordinator_hash)
            closure[coordinator_path] = coordinator_bytes
            dispatcher_hash = _sha(_literal(coordinator_bytes, "DISPATCHER_SHA256"), "dispatcher")
            dispatcher_path = REVISION / "dispatch_stage1_v10k_parallel_v5_via_gpu2.py"
            closure[dispatcher_path] = _stable_bytes(dispatcher_path, dispatcher_hash)

        uploader = _module_from_bytes("_stage1_reviewed_transport_root", UPLOADER, uploader_bytes)
        uploader._reject_transport_module_pollution()
        # Windows handles deny write/delete sharing for the entire project
        # closure while legacy modules perform their otherwise path-based loads.
        project_directories = [ROOT, ROOT / "scripts", REVISION]
        if (
            payload_path.name == "dispatch_stage1_v10k_parallel_v5_via_gpu2.py"
            and "--launch" in payload_args
        ):
            project_directories.extend(
                [
                    ROOT / "logs",
                    ROOT / "logs/stage1_v10k_launch_invocation_claims",
                ]
            )
        directory_identities = []
        for directory in project_directories:
            if directory.is_symlink():
                raise BootstrapError("project closure directory is a symlink")
            resolved_directory = directory.resolve(strict=True)
            if os.path.normcase(str(resolved_directory)) != os.path.normcase(
                str(Path(os.path.abspath(directory)))
            ):
                raise BootstrapError("project closure directory traverses a reparse point")
            observed = os.stat(resolved_directory, follow_symlinks=False)
            directory_identities.append((resolved_directory, observed.st_dev, observed.st_ino))
            handles.append(uploader._open_windows_seal_handle(resolved_directory, directory=True))
        for path in (*closure, payload_path, UPLOADER, Path(__file__)):
            handles.append(uploader._open_windows_seal_handle(path, directory=False))
        for directory, device, inode in directory_identities:
            observed = os.stat(directory, follow_symlinks=False)
            if (observed.st_dev, observed.st_ino) != (device, inode) or directory.resolve(
                strict=True
            ) != directory:
                raise BootstrapError("project closure directory changed while sealing")
        for path, first in closure.items():
            if _stable_bytes(path, hashlib.sha256(first).hexdigest()) != first:
                raise BootstrapError("project dependency changed while sealing")

        verified_paramiko = uploader._load_verified_paramiko()
        helper = types.ModuleType(HELPER_NAME)
        helper.env_secret = uploader._env_secret
        sys.modules[HELPER_NAME] = helper
        v3_path = REVISION / "dispatch_stage1_v10k_parallel_v3_via_gpu2.py"
        v3 = _module_from_bytes(
            "dispatch_stage1_v10k_parallel_v3_via_gpu2", v3_path, closure[v3_path]
        )
        if getattr(v3, "paramiko", None) is not verified_paramiko:
            raise BootstrapError("v3 dispatcher did not consume sealed Paramiko")
        marker = types.ModuleType("stage1_v5_secure_runtime")
        marker.paramiko = verified_paramiko
        marker.project_sources = closure
        marker.project_handles = handles
        marker.allowed_sys_path = allowed_sys_path
        marker.controller_python = str(CONTROLLER_PYTHON.resolve(strict=True))
        marker.controller_python_sha256 = CONTROLLER_PYTHON_SHA256
        marker.bootstrap_sha256 = args.expected_bootstrap_sha256
        marker.payload_sha256 = args.expected_payload_sha256
        sys.modules[marker.__name__] = marker

        previous_argv = sys.argv
        try:
            sys.argv = [str(payload_path), *payload_args]
            module = types.ModuleType("__main__")
            module.__file__ = str(payload_path)
            module.__package__ = ""
            module.__dict__["__stage1_secure_bootstrap__"] = True
            exec(compile(payload, str(payload_path), "exec", dont_inherit=True), module.__dict__)
        finally:
            sys.argv = previous_argv
        return 0
    except SystemExit as exc:
        return int(exc.code or 0)
    except BaseException as exc:
        print(f"stage1_secure_bootstrap_failed:{type(exc).__name__}", file=sys.stderr)
        return 2
    finally:
        # Paramiko's process-lifetime seal is released only after Session and
        # payload cleanup. Project handles follow it and never close earlier.
        uploader = sys.modules.get("_stage1_reviewed_transport_root")
        if uploader is not None:
            try:
                uploader._release_active_transport_seal()
            except BaseException:
                pass
            for handle in reversed(handles):
                try:
                    uploader.ctypes.windll.kernel32.CloseHandle(uploader.ctypes.c_void_p(handle))
                except BaseException:
                    pass


if __name__ == "__main__":
    raise SystemExit(main())
