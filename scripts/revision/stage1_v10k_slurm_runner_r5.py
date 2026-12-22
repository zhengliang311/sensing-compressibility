"""Fresh r5 lower-grandchild recovery on one scheduler-owned CPU node."""

from __future__ import annotations

import json
import math
import os
import socket
import sys
from pathlib import Path
from typing import BinaryIO

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import stage1_v10k_slurm_runner_v1 as engine

PREFIX = "all4_w10_09750000_09781250_recert_r5"
LOWER = 0.975
UPPER = 0.978125
PARENT_PREFIX = "all4_w10_09750000_09812500_recert_r4"
PARENT_RUN_ID = "slot3_09750000_09812500_r4_slurm_20260920T232334Z"
PARENT_SLURM_JOB_ID = "19140"
RUN_ID_PREFIX = "slot3_09750000_09781250_r5_slurm_"
PARENT_INTERVAL = [0.975, 0.98125]
PARENT_RESIDUAL_GATE = 1e-7
EXPECTED_EXCEEDANCE_COUNT = 2
PARENT_EVIDENCE_HASHES = {
    "exit.json": "30170f36c60b15c207c38c74d9b8eb65e713ba749f67fa3f105bad58db35c0f5",
    "staging.json": "bfe4e9afe2a5deae5c3ea90208d74e483daf3aec295d2512bf9a8591692383aa",
    "staging.npz": "37202cbfce9946d74e6549addb759d932b8086d4b0e6d87030b27c83d85ccf4e",
    "staging.time": "5cf149577a41b7fd25a193bdc49feca4803e047bc3e305f15051bbfbf413a30e",
}


class LockBundle:
    """Close the legacy shared guard and one-node V10k lock together."""

    def __init__(self, streams: list[BinaryIO]) -> None:
        self.streams = streams

    def close(self) -> None:
        while self.streams:
            self.streams.pop().close()


def acquire_parallel_lock_bundle(root: Path) -> LockBundle:
    """Allow cross-node Slurm peers while excluding legacy and same-node V10k."""

    import fcntl

    legacy_path = root / ".direct_locks/stage1_v10k.lock"
    legacy_path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(legacy_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    legacy = os.fdopen(descriptor, "ab", buffering=0)
    try:
        fcntl.flock(legacy.fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
    except OSError as exc:
        legacy.close()
        raise engine.SlurmRunError(
            f"legacy exclusive V10k guard is held: {legacy_path}"
        ) from exc

    node = socket.gethostname().split(".", maxsplit=1)[0]
    node_path = root / ".direct_locks/resources" / f"{node}.v10k.lock"
    try:
        node_lock = engine.v3.acquire_lock(node_path)
    except Exception:
        legacy.close()
        raise
    return LockBundle([legacy, node_lock])


def validate_r4_failure_lineage(root: Path) -> dict[str, object]:
    run_dir = root / ".slurm_runs/stage1_v10k" / PARENT_RUN_ID
    staging_prefix = run_dir / "staging" / PARENT_PREFIX
    evidence = {
        "exit.json": run_dir / "exit.json",
        "staging.json": staging_prefix.with_suffix(".json"),
        "staging.npz": staging_prefix.with_suffix(".npz"),
        "staging.time": Path(f"{staging_prefix}.time.txt"),
    }
    for name, path in evidence.items():
        if not path.is_file() or path.stat().st_size <= 0:
            raise engine.SlurmRunError(f"missing r4 failure evidence: {path}")
        actual = engine.v3.sha256_file(path)
        if actual != PARENT_EVIDENCE_HASHES[name]:
            raise engine.SlurmRunError(
                f"r4 failure evidence differs for {name}: {actual}"
            )

    exit_payload = json.loads(evidence["exit.json"].read_text(encoding="utf-8"))
    exact_exit = {
        "run_id": PARENT_RUN_ID,
        "slurm_job_id": PARENT_SLURM_JOB_ID,
        "prefix": PARENT_PREFIX,
        "status": "solver_failed",
        "reason": "solver_returncode_1",
        "exit_code": 1,
        "solver_returncode": 1,
    }
    for key, expected in exact_exit.items():
        if exit_payload.get(key) != expected:
            raise engine.SlurmRunError(
                f"r4 terminal lineage mismatch {key}: {exit_payload.get(key)!r}"
            )
    if [float(value) for value in exit_payload.get("interval", [])] != PARENT_INTERVAL:
        raise engine.SlurmRunError("r4 terminal interval differs from consumed parent")

    metadata = json.loads(evidence["staging.json"].read_text(encoding="utf-8"))
    if metadata.get("status") != "quality_gate_failed":
        raise engine.SlurmRunError("r4 staging result is not a quality-gate failure")
    if [float(value) for value in metadata.get("interval", [])] != PARENT_INTERVAL:
        raise engine.SlurmRunError("r4 staging interval differs from consumed parent")
    if float(metadata.get("max_relative_residual_allowed", math.nan)) != (
        PARENT_RESIDUAL_GATE
    ):
        raise engine.SlurmRunError("r4 residual gate differs")
    recorded_max = float(metadata.get("relative_residual_max", math.nan))
    if not math.isfinite(recorded_max) or recorded_max <= PARENT_RESIDUAL_GATE:
        raise engine.SlurmRunError("r4 staging result does not prove residual failure")
    with np.load(evidence["staging.npz"], allow_pickle=False) as arrays:
        eigenvalues = np.asarray(arrays["eigenvalues"], dtype=np.float64)
        residual = np.asarray(arrays["relative_residual"], dtype=np.float64)
    if (
        residual.size <= 0
        or residual.shape != eigenvalues.shape
        or not np.all(np.isfinite(residual))
        or not np.all(np.isfinite(eigenvalues))
    ):
        raise engine.SlurmRunError("r4 diagnostic arrays are invalid")
    actual_max = float(np.max(residual))
    if not math.isclose(actual_max, recorded_max, rel_tol=1e-12, abs_tol=1e-15):
        raise engine.SlurmRunError("r4 residual metadata differs from diagnostic NPZ")
    exceedance = residual > PARENT_RESIDUAL_GATE
    if int(np.count_nonzero(exceedance)) != EXPECTED_EXCEEDANCE_COUNT:
        raise engine.SlurmRunError("r4 residual exceedance count differs")
    if not np.all((eigenvalues[exceedance] >= LOWER) & (eigenvalues[exceedance] < UPPER)):
        raise engine.SlurmRunError("r4 residual failures are not confined to r5 child")

    canonical = root / engine.RESULT_DIR_REL / PARENT_PREFIX
    forbidden = (
        canonical.with_suffix(".json"),
        canonical.with_suffix(".npz"),
        Path(f"{canonical}.time.txt"),
        run_dir / "published.json",
        root / ".slurm_claims/stage1_v10k" / PARENT_PREFIX / "complete.json",
    )
    existing = [str(path) for path in forbidden if path.exists()]
    if existing:
        raise engine.SlurmRunError(f"consumed r4 failure has publication state: {existing}")
    required_consumption = (
        root / ".slurm_claims/stage1_v10k" / PARENT_PREFIX / "claim.json",
        root / ".slurm_submit_intents/stage1_v10k" / f"{PARENT_PREFIX}.json",
    )
    missing = [str(path) for path in required_consumption if not path.is_file()]
    if missing:
        raise engine.SlurmRunError(f"r4 consumed identity is incomplete: {missing}")
    return exit_payload


def configure_engine() -> None:
    engine.PREFIX = PREFIX
    engine.LOWER = LOWER
    engine.UPPER = UPPER
    engine.PARENT_PREFIX = PARENT_PREFIX
    engine.PARENT_RUN_ID = PARENT_RUN_ID
    engine.RUN_ID_PREFIX = RUN_ID_PREFIX
    engine.EXECUTION_PROTOCOL = "slurm_managed_node_isolated_v2"
    engine.validate_parent_lineage = validate_r4_failure_lineage
    engine.acquire_global_v10k_lock = acquire_parallel_lock_bundle


def main(argv: list[str] | None = None) -> int:
    configure_engine()
    return engine.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
