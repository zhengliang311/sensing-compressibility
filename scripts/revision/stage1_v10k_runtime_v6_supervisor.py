"""Supervisor-equivalent, pre-claim runtime smoke for Stage-1 V6.

The V6 supervisor loads scientific modules normally from a root-owned,
content-addressed runtime.  It intentionally has no one-FD-per-file closure
and no ``/proc/self/fd`` Python extension loader.  This candidate exposes only
pre-claim smoke modes; scientific execution remains disabled until live
storage, sudo, relocation and seven-node evidence have been reviewed.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import importlib
import json
import math
import os
import stat
import subprocess
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any

try:
    import resource
except ImportError:  # pragma: no cover - imported only for static Windows review/tests
    resource = None  # type: ignore[assignment]

RUNTIME_PARENT = Path("/var/lib/sensing-compressibility/runtime-v6")
CONTRACT_FILE = Path(__file__).with_name("stage1_v10k_runtime_v6_contract.py")
CONTRACT_SHA256 = "65c965e49ba89db0cfab79ca6b733080539f96f5ae5333b814940864c0fb202e"
SUPERVISOR_BUNDLE_NAME = "stage1_v10k_runtime_v6_supervisor.py"
ROOT_HELPER_BUNDLE_NAME = "stage1_v10k_runtime_v6_root_helper.py"
INTERNAL_INDEX = ".stage1-runtime-index.json"
INTERNAL_COLLECTION = ".stage1-runtime-collection.json"
INTERNAL_REVIEW = ".stage1-external-review.json"
INTERNAL_MANIFEST = ".stage1-reviewed-manifest.json"
INTERNAL_RECEIPT = ".stage1-seal-receipt.json"
BASH_PATH = "/bin/bash"
NICE_PATH = "/usr/bin/nice"
TASKSET_PATH = "/usr/bin/taskset"
TIME_PATH = "/usr/bin/time"
ENV_PATH = "/usr/bin/env"
CHILD_SHELL = 'set -Eeuo pipefail; exec /usr/bin/env -i "$@"'
LOCK_FD_COUNT = 13
RESIDUAL_LIMIT_NUMERATOR = 1
RESIDUAL_LIMIT_DENOMINATOR = 10_000_000


class SupervisorError(RuntimeError):
    """The immutable runtime or supervisor-equivalent smoke is not exact."""


class UnknownSmokeActiveError(SupervisorError):
    """The ephemeral child may still exist; no claim or launch may follow."""


def _stable_read(path: Path, expected: str) -> bytes:
    if path.is_symlink():
        raise SupervisorError(f"sealed file is a symlink: {path}")
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise SupervisorError(f"sealed file is not regular: {path}")
        digest = hashlib.sha256()
        chunks: list[bytes] = []
        while True:
            block = os.read(descriptor, 1024 * 1024)
            if not block:
                break
            digest.update(block)
            chunks.append(block)
        after = os.fstat(descriptor)
        if (before.st_dev, before.st_ino, before.st_size) != (
            after.st_dev,
            after.st_ino,
            after.st_size,
        ):
            raise SupervisorError(f"sealed file changed during read: {path}")
        payload = b"".join(chunks)
        if len(payload) != before.st_size or digest.hexdigest() != expected:
            raise SupervisorError(f"sealed file fingerprint differs: {path}")
        return payload
    finally:
        os.close(descriptor)


def _load_contract() -> ModuleType:
    if len(CONTRACT_SHA256) != 64:
        raise SupervisorError("V6 contract fingerprint is not pinned")
    contract_path = CONTRACT_FILE.absolute()
    if CONTRACT_FILE.is_symlink():
        raise SupervisorError("V6 contract path is a symlink")
    source = _stable_read(contract_path, CONTRACT_SHA256)
    module = ModuleType("stage1_v10k_runtime_v6_contract_for_supervisor")
    module.__file__ = str(CONTRACT_FILE)
    module.__package__ = ""
    exec(compile(source, str(CONTRACT_FILE), "exec", dont_inherit=True), module.__dict__)
    return module


def _load_json(payload: bytes, label: str) -> Any:
    try:
        return json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SupervisorError(f"{label} is not JSON") from exc


def _load_runtime_documents(
    runtime_root: Path,
    expected_manifest_sha256: str,
) -> tuple[ModuleType, dict[str, Any], dict[str, Any]]:
    contract = _load_contract()
    manifest_payload = _stable_read(runtime_root / INTERNAL_MANIFEST, expected_manifest_sha256)
    manifest_value = _load_json(manifest_payload, "reviewed manifest")
    if not isinstance(manifest_value, dict):
        raise SupervisorError("reviewed manifest is not an object")
    try:
        index_digest = contract.require_digest(
            manifest_value.get("runtime_index_sha256"), "runtime index SHA256"
        )
        collection_digest = contract.require_digest(
            manifest_value.get("collection_payload_sha256"), "collection SHA256"
        )
        review_digest = contract.require_digest(
            manifest_value.get("review_record_sha256"), "review SHA256"
        )
    except contract.ContractError as exc:
        raise SupervisorError(str(exc)) from exc
    index_payload = _stable_read(runtime_root / INTERNAL_INDEX, index_digest)
    collection_payload = _stable_read(runtime_root / INTERNAL_COLLECTION, collection_digest)
    review_payload = _stable_read(runtime_root / INTERNAL_REVIEW, review_digest)
    try:
        index = contract.validate_runtime_index_payload(
            _load_json(index_payload, "runtime index"), index_payload
        )
        collection = contract.validate_collection_payload(
            _load_json(collection_payload, "runtime collection"),
            collection_payload,
            index=index,
            index_payload=index_payload,
        )
        review = contract.validate_review_record(
            _load_json(review_payload, "external review"),
            review_payload,
            collection_payload=collection_payload,
            index_payload=index_payload,
        )
        derived = contract.derive_reviewed_manifest(
            index=index,
            index_payload=index_payload,
            collection=collection,
            collection_payload=collection_payload,
            review=review,
            review_payload=review_payload,
        )
        manifest = contract.validate_reviewed_manifest(
            manifest_value, manifest_payload, derived=derived
        )
    except contract.ContractError as exc:
        raise SupervisorError(f"runtime document contract differs: {exc}") from exc
    return contract, manifest, index


def _verify_root_owned_path(runtime_root: Path, manifest_sha256: str) -> None:
    expected = RUNTIME_PARENT / manifest_sha256
    if runtime_root != expected or runtime_root.resolve(strict=True) != expected:
        raise SupervisorError("runtime root is not its exact content-addressed path")
    current = runtime_root
    while True:
        observed = os.lstat(current)
        if (
            not stat.S_ISDIR(observed.st_mode)
            or stat.S_ISLNK(observed.st_mode)
            or observed.st_uid != 0
            or observed.st_gid != 0
            or observed.st_mode & 0o022
        ):
            raise SupervisorError(f"runtime root ancestry is mutable: {current}")
        if current == current.parent:
            break
        current = current.parent


def _verify_sealed_program(
    runtime_root: Path,
    record: dict[str, Any],
    *,
    actual_path: Path | None = None,
) -> Path:
    expected = runtime_root / record["runtime_relpath"]
    if actual_path is not None:
        lexical = actual_path.absolute()
        if actual_path.is_symlink() or lexical != expected:
            raise SupervisorError("running V6 program path differs from the reviewed runtime")
    _stable_read(expected, record["sha256"])
    return expected


def _configure_python_paths(runtime_root: Path, manifest: dict[str, Any]) -> None:
    if any(name in sys.modules for name in ("numpy", "scipy", "petsc4py", "slepc4py")):
        raise SupervisorError("scientific module was imported before path confinement")
    reviewed: list[str] = []
    for relative in manifest["python_search_paths"]:
        path = runtime_root / relative
        if path.is_symlink():
            raise SupervisorError("reviewed Python search directory is a symlink")
        observed = os.lstat(path)
        if (
            not stat.S_ISDIR(observed.st_mode)
            or observed.st_uid != 0
            or observed.st_gid != 0
            or observed.st_mode & 0o022
        ):
            raise SupervisorError("reviewed Python search directory is mutable")
        reviewed.append(str(path))
    sys.path[:] = reviewed


def _runtime_relative(runtime_root: Path, path: str) -> str:
    resolved_root = os.path.realpath(runtime_root)
    resolved = os.path.realpath(path)
    try:
        common = os.path.commonpath((resolved_root, resolved))
    except ValueError as exc:
        raise SupervisorError(
            "Python origin and runtime root are on different filesystems"
        ) from exc
    if common != resolved_root or resolved == resolved_root:
        raise SupervisorError(f"Python origin escapes the immutable runtime: {path}")
    return os.path.relpath(resolved, resolved_root).replace(os.sep, "/")


def _audit_loaded_python_modules(
    runtime_root: Path,
    index: dict[str, Any],
) -> dict[str, Any]:
    """Hash every loaded path module; built-in/frozen code is bound by Python."""

    indexed = {
        entry["runtime_relpath"]: entry for entry in index["entries"] if entry["kind"] == "file"
    }
    path_modules: dict[str, list[str]] = {}
    builtin_or_frozen: list[str] = []
    for name, module in sorted(sys.modules.items()):
        if module is None:
            continue
        specification = getattr(module, "__spec__", None)
        origin = getattr(specification, "origin", None)
        if origin in {"built-in", "frozen"}:
            builtin_or_frozen.append(name)
            continue
        if origin is None:
            locations = getattr(specification, "submodule_search_locations", None)
            if locations is None:
                if name != "__main__":
                    raise SupervisorError(f"loaded module has no reviewable origin: {name}")
                builtin_or_frozen.append(name)
                continue
            for location in locations:
                _runtime_relative(runtime_root, os.fspath(location))
            builtin_or_frozen.append(name)
            continue
        if not isinstance(origin, str) or not origin.startswith("/"):
            raise SupervisorError(f"loaded module origin is not absolute: {name}")
        if origin.endswith((".pyc", ".pyo")) or "/__pycache__/" in origin:
            raise SupervisorError(f"bytecode loading is forbidden: {name}")
        relative = _runtime_relative(runtime_root, origin)
        entry = indexed.get(relative)
        if entry is None:
            raise SupervisorError(f"loaded module is absent from the runtime index: {name}")
        _stable_read(runtime_root / relative, entry["sha256"])
        path_modules.setdefault(relative, []).append(name)
    return {
        "path_module_count": sum(len(names) for names in path_modules.values()),
        "unique_module_file_count": len(path_modules),
        "builtin_or_frozen_module_count": len(builtin_or_frozen),
    }


def _audit_python_startup(runtime_root: Path, index: dict[str, Any]) -> dict[str, Any]:
    for value in (
        sys.executable,
        sys.prefix,
        sys.exec_prefix,
        sys.base_prefix,
        sys.base_exec_prefix,
    ):
        _runtime_relative(runtime_root, value)
    for entry in sys.path:
        if not isinstance(entry, str) or not entry or not entry.startswith("/"):
            raise SupervisorError("Python startup search path is not absolute")
        _runtime_relative(runtime_root, entry)
    return _audit_loaded_python_modules(runtime_root, index)


def _exact_environment(
    contract: ModuleType,
    manifest: dict[str, Any],
    runtime_root: Path,
) -> dict[str, str]:
    try:
        environment = contract.materialize_science_environment(
            manifest["science_environment"], str(runtime_root)
        )
    except contract.ContractError as exc:
        raise SupervisorError(f"science environment materialization differs: {exc}") from exc
    if dict(os.environ) != environment:
        raise SupervisorError("supervisor environment differs from the reviewed clean environment")
    return environment


def _fd_count(pid: int | None = None) -> int:
    target = "self" if pid is None else str(pid)
    return len(os.listdir(f"/proc/{target}/fd"))


class FdBudget:
    def __init__(
        self,
        contract: ModuleType,
        manifest: dict[str, Any],
        *,
        inherited_lock_fds: int = 0,
    ) -> None:
        if resource is None:
            raise SupervisorError("POSIX resource limits are unavailable")
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        reviewed = manifest["rlimit_nofile"]
        if soft != reviewed or hard != reviewed:
            raise SupervisorError("RLIMIT_NOFILE does not equal the reviewed soft/hard limit")
        self.limit = reviewed
        self.peak = _fd_count()
        if (
            type(inherited_lock_fds) is not int
            or inherited_lock_fds < 0
            or self.peak - inherited_lock_fds < 3
        ):
            raise SupervisorError("inherited lock FD baseline adjustment differs")
        try:
            self.plan = contract.compute_rlimit_budget(baseline_fds=self.peak - inherited_lock_fds)
        except contract.ContractError as exc:
            raise SupervisorError(str(exc)) from exc
        if self.plan["required_rlimit_nofile"] > self.limit:
            raise SupervisorError("reviewed RLIMIT_NOFILE cannot satisfy the static V6 budget")

    def observe(self, pid: int | None = None) -> None:
        try:
            value = _fd_count(pid)
        except (FileNotFoundError, ProcessLookupError):
            return
        self.peak = max(self.peak, value)

    def finish(self) -> dict[str, int]:
        self.observe()
        if self.peak + self.plan["safety_margin"] > self.limit:
            raise SupervisorError("observed FD peak consumes the reviewed safety margin")
        return {
            **self.plan,
            "configured_soft_hard_limit": self.limit,
            "observed_peak_fds": self.peak,
        }


def _module_origin(module: Any) -> str:
    specification = getattr(module, "__spec__", None)
    origin = getattr(specification, "origin", None) or getattr(module, "__file__", None)
    if not isinstance(origin, str) or not origin.startswith("/"):
        raise SupervisorError("scientific module lacks an absolute origin")
    if origin.startswith("/proc/self/fd/"):
        raise SupervisorError("V6 forbids /proc/self/fd extension module loading")
    return os.path.realpath(origin)


def _import_scientific_stack(
    runtime_root: Path,
    manifest: dict[str, Any],
) -> tuple[dict[str, Any], Any, Any]:
    expected = {item["name"]: item for item in manifest["modules"]}
    modules: dict[str, Any] = {}
    for name in ("numpy", "scipy", "petsc4py", "slepc4py"):
        module = importlib.import_module(name)
        record = expected[name]
        wanted = os.path.realpath(runtime_root / record["runtime_relpath"])
        if (
            _module_origin(module) != wanted
            or str(getattr(module, "__version__", "")) != record["version"]
        ):
            raise SupervisorError(f"scientific module identity differs: {name}")
        modules[name] = module
    modules["slepc4py"].init([])
    from petsc4py import PETSc
    from slepc4py import SLEPc

    return modules, PETSc, SLEPc


def _petsc_slepc_selftest(PETSc: Any, SLEPc: Any) -> dict[str, int]:
    matrix = PETSc.Mat().createAIJ([4, 4], nnz=3, comm=PETSc.COMM_SELF)
    eps = None
    try:
        for row in range(4):
            matrix.setValue(row, row, 2.0)
            if row:
                matrix.setValue(row, row - 1, -1.0)
            if row + 1 < 4:
                matrix.setValue(row, row + 1, -1.0)
        matrix.assemblyBegin()
        matrix.assemblyEnd()
        eps = SLEPc.EPS().create(comm=PETSc.COMM_SELF)
        eps.setOperators(matrix)
        eps.setProblemType(SLEPc.EPS.ProblemType.HEP)
        eps.setType(SLEPc.EPS.Type.KRYLOVSCHUR)
        eps.setWhichEigenpairs(SLEPc.EPS.Which.ALL)
        eps.setInterval(0.0, 5.0)
        eps.setTolerances(tol=1e-9, max_it=1000)
        transform = eps.getST()
        transform.setType(SLEPc.ST.Type.SINVERT)
        ksp = transform.getKSP()
        ksp.setType(PETSc.KSP.Type.PREONLY)
        ksp.getPC().setType(PETSc.PC.Type.CHOLESKY)
        eps.setUp()
        eps.solve()
        reason = int(eps.getConvergedReason())
        count = int(eps.getConverged())
        if reason <= 0 or count <= 0:
            raise SupervisorError("PETSc/SLEPc supervisor-equivalent self-test did not converge")
        return {"converged_reason": reason, "eigenpair_count": count}
    finally:
        if eps is not None:
            eps.destroy()
        matrix.destroy()


def _validate_synthetic_result(numpy: Any) -> dict[str, int]:
    eigenvalues = numpy.asarray([0.25, 1.0, 2.5], dtype=numpy.float64)
    modal_energy = numpy.asarray([3.0, 2.0, 1.0], dtype=numpy.float64)
    residual = numpy.asarray([1e-10, 2e-10, 5e-10], dtype=numpy.float64)
    for name, values in {
        "eigenvalues": eigenvalues,
        "modal_energy": modal_energy,
        "relative_residual": residual,
    }.items():
        if values.shape != (3,) or not bool(numpy.all(numpy.isfinite(values))):
            raise SupervisorError(f"synthetic result validator rejected {name}")
    if bool(numpy.any(numpy.diff(eigenvalues) < 0)) or bool(numpy.any(modal_energy < 0)):
        raise SupervisorError("synthetic result ordering or energy differs")
    residual_scaled = int(math.ceil(float(numpy.max(residual)) * RESIDUAL_LIMIT_DENOMINATOR))
    if residual_scaled > RESIDUAL_LIMIT_NUMERATOR:
        raise SupervisorError("synthetic result violates the residual contract")
    return {"eigenpair_count": 3, "residual_scaled_ceiling": residual_scaled}


class _DlPhdrInfo(ctypes.Structure):
    _fields_ = [
        ("dlpi_addr", ctypes.c_void_p),
        ("dlpi_name", ctypes.c_char_p),
        ("dlpi_phdr", ctypes.c_void_p),
        ("dlpi_phnum", ctypes.c_ushort),
    ]


def _dl_iterate_paths() -> set[str]:
    libc = ctypes.CDLL(None)
    iterate = getattr(libc, "dl_iterate_phdr", None)
    if iterate is None:
        raise SupervisorError("dl_iterate_phdr is unavailable")
    observed: set[str] = set()
    callback_type = ctypes.CFUNCTYPE(
        ctypes.c_int, ctypes.POINTER(_DlPhdrInfo), ctypes.c_size_t, ctypes.c_void_p
    )

    @callback_type
    def callback(info: Any, _size: int, _data: Any) -> int:
        raw = info.contents.dlpi_name
        if raw:
            decoded = os.fsdecode(raw)
            if decoded.startswith("/"):
                observed.add(os.path.realpath(decoded))
        return 0

    iterate.argtypes = [callback_type, ctypes.c_void_p]
    iterate.restype = ctypes.c_int
    if iterate(callback, None) != 0:
        raise SupervisorError("dl_iterate_phdr did not complete")
    observed.add(os.path.realpath(sys.executable))
    return observed


def _proc_map_paths() -> set[str]:
    observed: set[str] = set()
    with open("/proc/self/maps", encoding="utf-8") as stream:
        for line in stream:
            fields = line.rstrip("\n").split(None, 5)
            if len(fields) < 6 or not fields[5].startswith("/"):
                continue
            if fields[5].endswith(" (deleted)"):
                raise SupervisorError("a deleted native mapping is active")
            observed.add(os.path.realpath(fields[5]))
    return observed


def _hash_path(path: str) -> tuple[int, str]:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise SupervisorError(f"mapped object is not regular: {path}")
        digest = hashlib.sha256()
        while block := os.read(descriptor, 1024 * 1024):
            digest.update(block)
        after = os.fstat(descriptor)
        if (before.st_dev, before.st_ino, before.st_size) != (
            after.st_dev,
            after.st_ino,
            after.st_size,
        ):
            raise SupervisorError(f"mapped object changed during audit: {path}")
        return before.st_size, digest.hexdigest()
    finally:
        os.close(descriptor)


def _audit_native_mappings(
    runtime_root: Path,
    manifest: dict[str, Any],
    node: str,
) -> dict[str, Any]:
    host = next((item for item in manifest["mapping_pins_by_host"] if item["host"] == node), None)
    if host is None:
        raise SupervisorError("node mapping contract is absent")
    pinned: dict[str, dict[str, Any]] = {}
    required: set[str] = set()
    for pin in host["pins"]:
        path = (
            os.path.realpath(runtime_root / pin["path"])
            if pin["location"] == "bundle"
            else os.path.realpath(pin["path"])
        )
        if path in pinned:
            raise SupervisorError("mapping contract resolves two pins to one path")
        pinned[path] = pin
        if pin["required"]:
            required.add(path)
    proc_paths = _proc_map_paths()
    dl_paths = _dl_iterate_paths()
    observed = proc_paths | dl_paths
    unknown = observed - set(pinned)
    missing = required - observed
    if unknown:
        raise SupervisorError(f"unreviewed mapped objects: {sorted(unknown)}")
    if missing:
        raise SupervisorError(f"required mapped objects are absent: {sorted(missing)}")
    for path in sorted(observed):
        size, digest = _hash_path(path)
        pin = pinned[path]
        if size != pin["bytes"] or digest != pin["sha256"]:
            raise SupervisorError(f"mapped object identity differs: {path}")
    return {
        "mapped_paths": sorted(proc_paths),
        "dl_iterate_paths": sorted(dl_paths),
        "mapping_count": len(observed),
    }


def _parse_cpu_set(value: str) -> tuple[int, ...]:
    try:
        cpus = tuple(int(item) for item in value.split(","))
    except ValueError as exc:
        raise SupervisorError("CPU set contains a non-integer") from exc
    if len(cpus) != 12 or cpus != tuple(sorted(set(cpus))) or cpus[0] < 0:
        raise SupervisorError("CPU set must contain exactly 12 sorted unique CPUs")
    return cpus


def _anonymous_lock_fds() -> list[int]:
    if not hasattr(os, "memfd_create"):
        raise SupervisorError("memfd_create is required for non-persistent smoke lock FDs")
    descriptors: list[int] = []
    try:
        for index in range(LOCK_FD_COUNT):
            descriptor = os.memfd_create(
                f"stage1-v6-smoke-lock-{index}", getattr(os, "MFD_CLOEXEC", 0x0001)
            )
            os.write(descriptor, f"stage1-v6-smoke-lock-{index}\n".encode())
            os.lseek(descriptor, 0, os.SEEK_SET)
            descriptors.append(descriptor)
        return descriptors
    except BaseException:
        for descriptor in descriptors:
            os.close(descriptor)
        raise


def _verify_inherited_lock_fds(value: str) -> None:
    try:
        descriptors = tuple(int(item) for item in value.split(","))
    except ValueError as exc:
        raise SupervisorError("inherited smoke FD list is invalid") from exc
    if len(descriptors) != LOCK_FD_COUNT or len(set(descriptors)) != LOCK_FD_COUNT:
        raise SupervisorError("child did not receive exactly 13 anonymous lock FDs")
    for index, descriptor in enumerate(descriptors):
        observed = os.fstat(descriptor)
        if not stat.S_ISREG(observed.st_mode):
            raise SupervisorError("an inherited smoke lock FD is not an anonymous regular file")
        os.lseek(descriptor, 0, os.SEEK_SET)
        if os.read(descriptor, 128) != f"stage1-v6-smoke-lock-{index}\n".encode():
            raise SupervisorError("an inherited smoke lock FD payload differs")


def build_child_smoke_argv(
    *,
    runtime_root: Path,
    manifest_sha256: str,
    node: str,
    cpu_set: tuple[int, ...],
    inherited_fds: list[int],
    environment: dict[str, str],
    arg_max: int,
    page_size: int,
    contract: ModuleType,
    manifest: dict[str, Any],
) -> list[str]:
    python = runtime_root / manifest["python"]["runtime_relpath"]
    driver = runtime_root / manifest["runtime_driver"]["runtime_relpath"]
    child = [
        str(python),
        "-I",
        "-B",
        "-S",
        "-u",
        str(driver),
        "--mode",
        "selftest",
        "--runtime-root",
        str(runtime_root),
        "--expected-manifest-sha256",
        manifest_sha256,
        "--node",
        node,
        "--cpu-set",
        ",".join(map(str, cpu_set)),
        "--inherited-fds",
        ",".join(map(str, inherited_fds)),
    ]
    command = [
        NICE_PATH,
        "-n",
        "5",
        TASKSET_PATH,
        "-c",
        ",".join(map(str, cpu_set)),
        TIME_PATH,
        "-v",
        "-o",
        "/dev/null",
        ENV_PATH,
        "-i",
        "PATH=/usr/bin:/bin",
        BASH_PATH,
        "--noprofile",
        "--norc",
        "-c",
        CHILD_SHELL,
        "stage1-v6-child-selftest",
        *(f"{key}={value}" for key, value in sorted(environment.items())),
        *child,
    ]
    if "--force" in command:
        raise SupervisorError("V6 child smoke unexpectedly contains --force")
    try:
        contract.validate_linux_exec_budget(
            command,
            {},
            arg_max=arg_max,
            page_size=page_size,
        )
    except contract.ContractError as exc:
        raise SupervisorError(f"child smoke exec budget differs: {exc}") from exc
    return command


def _host_record(manifest: dict[str, Any], node: str) -> dict[str, Any]:
    record = next((item for item in manifest["observed_hosts"] if item["host"] == node), None)
    if record is None:
        raise SupervisorError("node host record is absent")
    if os.uname().nodename.split(".", 1)[0] != record["hostname"]:
        raise SupervisorError("kernel hostname differs from the reviewed node")
    return record


def _base_selftest(
    runtime_root: Path,
    manifest: dict[str, Any],
    node: str,
    index: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    modules, PETSc, SLEPc = _import_scientific_stack(runtime_root, manifest)
    petsc = _petsc_slepc_selftest(PETSc, SLEPc)
    result = _validate_synthetic_result(modules["numpy"])
    mappings = _audit_native_mappings(runtime_root, manifest, node)
    python_audit = _audit_loaded_python_modules(runtime_root, index)
    return {
        "petsc_slepc": petsc,
        "result_validator": result,
        "python_module_audit": python_audit,
    }, mappings


def run_preclaim_smoke(args: argparse.Namespace) -> dict[str, Any]:
    contract, manifest, index = _load_runtime_documents(
        args.runtime_root, args.expected_manifest_sha256
    )
    _verify_root_owned_path(args.runtime_root, args.expected_manifest_sha256)
    _audit_python_startup(args.runtime_root, index)
    _verify_sealed_program(
        args.runtime_root,
        manifest["runtime_contract"],
        actual_path=CONTRACT_FILE,
    )
    _verify_sealed_program(
        args.runtime_root,
        manifest["supervisor"],
        actual_path=Path(__file__),
    )
    _verify_sealed_program(args.runtime_root, manifest["python"])
    _verify_sealed_program(args.runtime_root, manifest["runtime_driver"])
    environment = _exact_environment(contract, manifest, args.runtime_root)
    host = _host_record(manifest, args.node)
    cpu_set = _parse_cpu_set(args.cpu_set)
    if not hasattr(os, "sched_getaffinity") or os.sched_getaffinity(0) != set(cpu_set):
        raise SupervisorError("outer supervisor CPU affinity differs from the reviewed CPU set")
    budget = FdBudget(contract, manifest)
    _configure_python_paths(args.runtime_root, manifest)
    outer_selftest, outer_mappings = _base_selftest(args.runtime_root, manifest, args.node, index)
    descriptors = _anonymous_lock_fds()
    try:
        budget.observe()
        command = build_child_smoke_argv(
            runtime_root=args.runtime_root,
            manifest_sha256=args.expected_manifest_sha256,
            node=args.node,
            cpu_set=cpu_set,
            inherited_fds=descriptors,
            environment=environment,
            arg_max=host["arg_max"],
            page_size=host["page_size"],
            contract=contract,
            manifest=manifest,
        )
        # The immutable ancestry is what makes this adjacent verification
        # stable through exec; keep it as the final filesystem operation.
        _verify_sealed_program(args.runtime_root, manifest["runtime_driver"])
        _verify_sealed_program(args.runtime_root, manifest["python"])
        process = subprocess.Popen(
            command,
            cwd=args.runtime_root,
            env={},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            pass_fds=tuple(descriptors),
            start_new_session=True,
            text=True,
        )
        deadline = time.monotonic() + 300
        while process.poll() is None and time.monotonic() < deadline:
            budget.observe()
            budget.observe(process.pid)
            time.sleep(0.01)
        if process.poll() is None:
            raise UnknownSmokeActiveError(
                "child self-test exceeded its watchdog; smoke state is UNKNOWN_SMOKE_ACTIVE"
            )
        try:
            stdout, stderr = process.communicate(timeout=5)
        except subprocess.TimeoutExpired as exc:
            raise UnknownSmokeActiveError(
                "child self-test control pipes did not close; smoke state is UNKNOWN_SMOKE_ACTIVE"
            ) from exc
        budget.observe()
        if process.returncode != 0:
            raise SupervisorError(f"child self-test failed rc={process.returncode}: {stderr!r}")
        try:
            child = json.loads(stdout)
        except json.JSONDecodeError as exc:
            raise SupervisorError("child self-test stdout is not one JSON object") from exc
        try:
            child = contract.validate_runtime_driver_receipt(
                child,
                stdout.encode("utf-8"),
                node=args.node,
                manifest_sha256=args.expected_manifest_sha256,
                cpu_set=list(cpu_set),
            )
        except contract.ContractError as exc:
            raise SupervisorError(f"child self-test receipt differs: {exc}") from exc
    finally:
        for descriptor in descriptors:
            os.close(descriptor)
    receipt = {
        "schema": "stage1_runtime_preclaim_smoke_v6",
        "node": args.node,
        "observed_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "manifest_sha256": args.expected_manifest_sha256,
        "runtime_index_sha256": manifest["runtime_index_sha256"],
        "cpu_set": list(cpu_set),
        "outer_selftest": outer_selftest,
        "outer_mappings": outer_mappings,
        "child_selftest": child,
        "fd_budget": budget.finish(),
        "lock_fd_protocol": "13_anonymous_memfd_no_persistent_lock",
        "read_only": True,
        "science_started": False,
        "claim_created": False,
        "intent_created": False,
    }
    payload = contract.canonical_document(receipt)
    try:
        contract.validate_node_smoke_receipt(
            receipt,
            payload,
            node=args.node,
            manifest_sha256=args.expected_manifest_sha256,
            runtime_index_sha256=manifest["runtime_index_sha256"],
        )
    except contract.ContractError as exc:
        raise SupervisorError(f"self-produced node smoke receipt differs: {exc}") from exc
    return receipt


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("preclaim-smoke",), required=True)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--expected-manifest-sha256", required=True)
    parser.add_argument(
        "--node", choices=tuple(f"node{index:03d}" for index in range(1, 8)), required=True
    )
    parser.add_argument("--cpu-set", required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    try:
        supplied = sys.argv[1:] if argv is None else argv
        if "--force" in supplied:
            raise SupervisorError("--force is forbidden")
        args = parse_args(argv)
        result = run_preclaim_smoke(args)
        print(json.dumps(result, sort_keys=True, separators=(",", ":")), flush=True)
        return 0
    except UnknownSmokeActiveError as exc:
        print(
            json.dumps(
                {
                    "schema": "stage1_runtime_preclaim_smoke_unknown_v6",
                    "error": str(exc),
                    "smoke_state": "UNKNOWN_SMOKE_ACTIVE",
                    "retry_allowed": False,
                    "claim_created": False,
                    "intent_created": False,
                    "science_started": False,
                },
                sort_keys=True,
                separators=(",", ":"),
            ),
            flush=True,
        )
        return 3
    except (SupervisorError, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(
            json.dumps(
                {
                    "schema": "stage1_runtime_preclaim_smoke_blocked_v6",
                    "error": str(exc),
                    "claim_created": False,
                    "intent_created": False,
                    "science_started": False,
                },
                sort_keys=True,
                separators=(",", ":"),
            ),
            flush=True,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
