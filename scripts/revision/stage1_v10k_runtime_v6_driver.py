"""Sealed Stage-1 V6 runtime driver candidate.

Only the solver-equivalent self-test is enabled.  The future science mode is
present solely as an explicit fail-closed boundary: no V10k calculation can be
started until the reviewed runtime, storage, sudo transport and all-node smoke
evidence have real pins.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import os
import stat
import sys
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType
from typing import Any

SUPERVISOR_FILE = Path(__file__).with_name("stage1_v10k_runtime_v6_supervisor.py")
SUPERVISOR_SHA256 = "2f830cca215bb9b77775db5737c26c50dbd021eb27f760c9ec7d70d63bb46749"
LOCK_FD_COUNT = 13
RESIDUAL_LIMIT_DENOMINATOR = 10_000_000


class DriverError(RuntimeError):
    """The sealed runtime driver cannot safely continue."""


@contextmanager
def _isolated_solver_stdio() -> Any:
    """Keep solver/PETSc diagnostics off the receipt-only control channel."""

    saved_stdout = os.dup(1)
    saved_stderr = os.dup(2)
    python_stdout = sys.stdout
    python_stderr = sys.stderr
    sink = open(os.devnull, "w", encoding="utf-8")
    try:
        python_stdout.flush()
        python_stderr.flush()
        os.dup2(sink.fileno(), 1)
        os.dup2(sink.fileno(), 2)
        sys.stdout = sink
        sys.stderr = sink
        yield
    finally:
        sink.flush()
        sys.stdout = python_stdout
        sys.stderr = python_stderr
        os.dup2(saved_stdout, 1)
        os.dup2(saved_stderr, 2)
        sink.close()
        os.close(saved_stderr)
        os.close(saved_stdout)


def _stable_source(path: Path, expected_sha256: str) -> bytes:
    if len(expected_sha256) != 64 or path.is_symlink():
        raise DriverError("runtime supervisor fingerprint or path is not pinned")
    descriptor = os.open(path.absolute(), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise DriverError("runtime supervisor is not regular")
        digest = hashlib.sha256()
        blocks: list[bytes] = []
        while True:
            block = os.read(descriptor, 1024 * 1024)
            if not block:
                break
            digest.update(block)
            blocks.append(block)
        after = os.fstat(descriptor)
        if (before.st_dev, before.st_ino, before.st_size) != (
            after.st_dev,
            after.st_ino,
            after.st_size,
        ):
            raise DriverError("runtime supervisor changed during stable read")
        payload = b"".join(blocks)
        if len(payload) != before.st_size or digest.hexdigest() != expected_sha256:
            raise DriverError("runtime supervisor fingerprint differs")
        return payload
    finally:
        os.close(descriptor)


def _load_supervisor() -> ModuleType:
    payload = _stable_source(SUPERVISOR_FILE, SUPERVISOR_SHA256)
    module = ModuleType("stage1_v10k_runtime_v6_supervisor_for_driver")
    module.__file__ = str(SUPERVISOR_FILE)
    module.__package__ = ""
    exec(compile(payload, str(SUPERVISOR_FILE), "exec", dont_inherit=True), module.__dict__)
    return module


def _verify_python_mode() -> None:
    if sys.flags.isolated != 1 or sys.flags.no_site != 1 or sys.flags.dont_write_bytecode != 1:
        raise DriverError("runtime driver requires Python -I -B -S")


def _load_solver_module(supervisor: ModuleType, path: Path, expected_sha256: str) -> Any:
    supervisor._stable_read(path, expected_sha256)
    specification = importlib.util.spec_from_file_location(
        "stage1_v10k_runtime_v6_sealed_solver", path
    )
    if specification is None or specification.loader is None:
        raise DriverError("sealed solver has no normal path loader")
    module = importlib.util.module_from_spec(specification)
    sys.modules[specification.name] = module
    try:
        specification.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(specification.name, None)
        raise
    origin = getattr(module.__spec__, "origin", None)
    if not isinstance(origin, str) or os.path.realpath(origin) != os.path.realpath(path):
        raise DriverError("sealed solver origin differs")
    if origin.startswith("/proc/self/fd/"):
        raise DriverError("runtime driver forbids /proc/self/fd module loading")
    return module


def _solver_selftest(
    supervisor: ModuleType, manifest: dict[str, Any], runtime_root: Path
) -> dict[str, int]:
    solver_path = runtime_root / manifest["solver"]["runtime_relpath"]
    solver = _load_solver_module(supervisor, solver_path, manifest["solver"]["sha256"])
    if not callable(getattr(solver, "solve_interval", None)):
        raise DriverError("sealed solver lacks solve_interval")
    numpy = sys.modules.get("numpy")
    scipy_sparse = sys.modules.get("scipy.sparse")
    if numpy is None:
        raise DriverError("NumPy is absent after the reviewed scientific import")
    if scipy_sparse is None:
        import scipy.sparse as scipy_sparse

    matrix = scipy_sparse.diags(
        diagonals=([-1.0] * 3, [2.0] * 4, [-1.0] * 3),
        offsets=(-1, 0, 1),
        shape=(4, 4),
        format="csr",
        dtype=numpy.float64,
    )
    with _isolated_solver_stdio():
        result = solver.solve_interval(matrix, 0.0, 5.0, 1e-9)
    if not isinstance(result, tuple) or len(result) != 7:
        raise DriverError("sealed solver self-test result shape differs")
    eigenvalues, vectors, residuals = result[:3]
    if (
        eigenvalues.shape != (4,)
        or vectors.shape != (4, 4)
        or residuals.shape != (4,)
        or not bool(numpy.all(numpy.isfinite(eigenvalues)))
        or not bool(numpy.all(numpy.isfinite(vectors)))
        or not bool(numpy.all(numpy.isfinite(residuals)))
        or bool(numpy.any(numpy.diff(eigenvalues) < 0))
    ):
        raise DriverError("sealed solver self-test arrays differ")
    residual_scaled = int(math.ceil(float(numpy.max(residuals)) * RESIDUAL_LIMIT_DENOMINATOR))
    if residual_scaled > 1:
        raise DriverError("sealed solver self-test exceeds the 1e-7 residual limit")
    return {"eigenpair_count": 4, "residual_scaled_ceiling": residual_scaled}


def run_selftest(args: argparse.Namespace) -> dict[str, Any]:
    _verify_python_mode()
    supervisor = _load_supervisor()
    supervisor._verify_inherited_lock_fds(args.inherited_fds)
    contract, manifest, index = supervisor._load_runtime_documents(
        args.runtime_root, args.expected_manifest_sha256
    )
    supervisor._verify_root_owned_path(args.runtime_root, args.expected_manifest_sha256)
    supervisor._audit_python_startup(args.runtime_root, index)
    supervisor._verify_sealed_program(
        args.runtime_root,
        manifest["runtime_driver"],
        actual_path=Path(__file__),
    )
    expected_python = args.runtime_root / manifest["python"]["runtime_relpath"]
    if Path(sys.executable).absolute() != expected_python:
        raise DriverError("runtime driver interpreter path differs")
    supervisor._verify_sealed_program(args.runtime_root, manifest["python"])
    supervisor._exact_environment(contract, manifest, args.runtime_root)
    cpu_set = supervisor._parse_cpu_set(args.cpu_set)
    if not hasattr(os, "sched_getaffinity") or os.sched_getaffinity(0) != set(cpu_set):
        raise DriverError("runtime driver CPU affinity differs")
    budget = supervisor.FdBudget(
        contract,
        manifest,
        inherited_lock_fds=LOCK_FD_COUNT,
    )
    supervisor._configure_python_paths(args.runtime_root, manifest)
    base_selftest, _initial_mappings = supervisor._base_selftest(
        args.runtime_root, manifest, args.node, index
    )
    solver_selftest = _solver_selftest(supervisor, manifest, args.runtime_root)
    supervisor._audit_loaded_python_modules(args.runtime_root, index)
    mappings = supervisor._audit_native_mappings(args.runtime_root, manifest, args.node)
    receipt = {
        "schema": "stage1_runtime_driver_selftest_v6",
        "node": args.node,
        "manifest_sha256": args.expected_manifest_sha256,
        "cpu_set": list(cpu_set),
        "anonymous_lock_fd_count": LOCK_FD_COUNT,
        "base_selftest": base_selftest,
        "solver_selftest": solver_selftest,
        "mappings": mappings,
        "fd_budget": budget.finish(),
        "science_started": False,
    }
    payload = contract.canonical_document(receipt)
    try:
        contract.validate_runtime_driver_receipt(
            receipt,
            payload,
            node=args.node,
            manifest_sha256=args.expected_manifest_sha256,
            cpu_set=list(cpu_set),
        )
    except contract.ContractError as exc:
        raise DriverError(f"self-produced runtime driver receipt differs: {exc}") from exc
    return receipt


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("selftest", "science"), required=True)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--expected-manifest-sha256", required=True)
    parser.add_argument(
        "--node",
        choices=tuple(f"node{index:03d}" for index in range(1, 8)),
        required=True,
    )
    parser.add_argument("--cpu-set", required=True)
    parser.add_argument("--inherited-fds", required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    try:
        supplied = sys.argv[1:] if argv is None else argv
        if "--force" in supplied:
            raise DriverError("--force is forbidden")
        args = parse_args(argv)
        if args.mode != "selftest":
            raise DriverError("V6 science mode remains disabled pending live capability review")
        result = run_selftest(args)
        print(json.dumps(result, sort_keys=True, separators=(",", ":")), flush=True)
        return 0
    except (DriverError, OSError, ValueError) as exc:
        print(
            json.dumps(
                {
                    "schema": "stage1_runtime_driver_blocked_v6",
                    "error": str(exc),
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
