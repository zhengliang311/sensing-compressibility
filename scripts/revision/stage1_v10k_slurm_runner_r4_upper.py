"""Recover the second half of the failed slot-3 r3 spectral interval."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import stage1_v10k_slurm_runner_r4 as failed_r3
import stage1_v10k_slurm_runner_r5_upper as prior_r5

engine = prior_r5.engine
PREFIX = "all4_w10_09812500_09875000_recert_r4"
LOWER = 0.98125
UPPER = 0.9875
PARENT_PREFIX = failed_r3.PARENT_PREFIX
PARENT_RUN_ID = failed_r3.PARENT_RUN_ID
PARENT_SLURM_JOB_ID = failed_r3.PARENT_SLURM_JOB_ID
PARENT_INTERVAL = failed_r3.PARENT_INTERVAL
PARENT_EVIDENCE_HASHES = failed_r3.PARENT_EVIDENCE_HASHES
RUN_ID_PREFIX = "slot3_09812500_09875000_r4_slurm_"
JOB_NAME = "s1-v10k-p0975"

LOWER_CHILD = {
    "prefix": prior_r5.DEPENDENCY_PREFIX,
    "run_id": prior_r5.DEPENDENCY_RUN_ID,
    "job_id": prior_r5.DEPENDENCY_SLURM_JOB_ID,
    "interval": prior_r5.DEPENDENCY_INTERVAL,
    "count": prior_r5.DEPENDENCY_EIGENPAIR_COUNT,
    "sha256": prior_r5.DEPENDENCY_RESULT_HASHES,
}
UPPER_CHILD = {
    "prefix": prior_r5.PREFIX,
    "run_id": "slot3_09781250_09812500_r5_slurm_20260924T001032Z",
    "job_id": "19162",
    "interval": [0.978125, 0.98125],
    "count": 66,
    "sha256": {
        "json": "7879658985d143109de56cc6accac9a354c0e9b4fe44e9f2b52c05d80a2120b6",
        "npz": "3a83f3983c6e60cff828af804381b7790004d0ca5e4bd72b6caa8b35f3bfbdf6",
        "time": "9a378882ea7adb04b51b29098d711aefbdcca4765d79226c810fb39c6fc02adc",
    },
}
EXPECTED_R3_COUNT = 267
EXPECTED_R3_UPPER_COUNT = 138
EXPECTED_R3_EXCEEDANCE_COUNT = 5
BOUNDARY_TOLERANCE = 1e-8
SPECTRAL_MATCH_ATOL = 1e-8
MODAL_MATCH_ATOL = 1e-6


def _published_child(root: Path, child: dict[str, object]) -> tuple[np.ndarray, np.ndarray]:
    prefix = str(child["prefix"])
    interval = [float(value) for value in child["interval"]]
    sha256 = child["sha256"]
    base = root / engine.RESULT_DIR_REL / prefix
    files = {
        "json": base.with_suffix(".json"),
        "npz": base.with_suffix(".npz"),
        "time": Path(f"{base}.time.txt"),
    }
    prior_r5._require_hashed_files(files, sha256, prefix)
    try:
        validation = engine.v3.validate_staged_result(
            files["json"], files["npz"], files["time"], *interval
        )
    except Exception as exc:
        raise engine.SlurmRunError(f"invalid published child {prefix}") from exc
    if validation["n_eigenpairs"] != child["count"]:
        raise engine.SlurmRunError(f"eigenpair count differs for {prefix}")

    run_dir = root / ".slurm_runs/stage1_v10k" / str(child["run_id"])
    claim_dir = root / ".slurm_claims/stage1_v10k" / prefix
    required = {
        "exit": run_dir / "exit.json",
        "published": run_dir / "published.json",
        "complete": claim_dir / "complete.json",
        "intent": root / ".slurm_submit_intents/stage1_v10k" / f"{prefix}.json",
    }
    missing = [name for name, path in required.items() if not path.is_file()]
    if missing:
        raise engine.SlurmRunError(f"incomplete publication for {prefix}: {missing}")
    terminal = json.loads(required["exit"].read_text(encoding="utf-8"))
    expected_terminal = {
        "run_id": child["run_id"],
        "slurm_job_id": child["job_id"],
        "prefix": prefix,
        "interval": interval,
        "status": "complete",
        "reason": "scientific_result_published",
        "exit_code": 0,
        "solver_returncode": 0,
    }
    for key, expected in expected_terminal.items():
        if terminal.get(key) != expected:
            raise engine.SlurmRunError(f"terminal {key} differs for {prefix}")
    expected_publication = {
        "state": "COMPLETED",
        "run_id": child["run_id"],
        "slurm_job_id": child["job_id"],
        "prefix": prefix,
        "interval": interval,
        "json_published_last": True,
        "sha256": sha256,
    }
    for label in ("published", "complete"):
        payload = json.loads(required[label].read_text(encoding="utf-8"))
        for key, expected in expected_publication.items():
            if payload.get(key) != expected:
                raise engine.SlurmRunError(f"{label} {key} differs for {prefix}")
    with np.load(files["npz"], allow_pickle=False) as arrays:
        eigenvalues = np.asarray(arrays["eigenvalues"], dtype=np.float64)
        modal_energy = np.asarray(arrays["modal_energy"], dtype=np.float64)
    return eigenvalues, modal_energy


def validate_upper_release_lineage(root: Path) -> dict[str, object]:
    """Require both accepted r5 grandchildren and a clear 0.98125 boundary."""
    failed = failed_r3.validate_r3_failure_lineage(root)
    staging = root / ".slurm_runs/stage1_v10k" / PARENT_RUN_ID / "staging" / PARENT_PREFIX
    with np.load(staging.with_suffix(".npz"), allow_pickle=False) as arrays:
        diagnostic = np.asarray(arrays["eigenvalues"], dtype=np.float64)
        energy = np.asarray(arrays["modal_energy"], dtype=np.float64)
        residual = np.asarray(arrays["relative_residual"], dtype=np.float64)
    if any(
        values.shape != (EXPECTED_R3_COUNT,) or not np.all(np.isfinite(values))
        for values in (diagnostic, energy, residual)
    ) or np.any(np.diff(diagnostic) <= 0):
        raise engine.SlurmRunError("r3 diagnostic arrays are invalid")
    bad = residual > 1e-7
    if int(np.count_nonzero(bad)) != EXPECTED_R3_EXCEEDANCE_COUNT or np.any(
        diagnostic[bad] >= LOWER
    ):
        raise engine.SlurmRunError("r3 residual failures are not confined below 0.98125")

    lower_values, lower_energy = _published_child(root, LOWER_CHILD)
    upper_values, upper_energy = _published_child(root, UPPER_CHILD)
    joined_values = np.concatenate((lower_values, upper_values))
    joined_energy = np.concatenate((lower_energy, upper_energy))
    if np.any(np.diff(joined_values) <= 0):
        raise engine.SlurmRunError("r5 grandchildren overlap at 0.978125")
    diagnostic_lower = diagnostic[diagnostic < LOWER]
    diagnostic_upper = diagnostic[(diagnostic >= LOWER) & (diagnostic < UPPER)]
    if diagnostic_lower.shape != joined_values.shape or diagnostic_upper.shape != (
        EXPECTED_R3_UPPER_COUNT,
    ):
        raise engine.SlurmRunError("r3 diagnostic split count differs")
    spectral_difference = float(np.max(np.abs(joined_values - diagnostic_lower)))
    energy_difference = float(np.max(np.abs(joined_energy - energy[: joined_values.size])))
    if spectral_difference > SPECTRAL_MATCH_ATOL or energy_difference > MODAL_MATCH_ATOL:
        raise engine.SlurmRunError("r5 grandchildren do not reproduce r3 lower spectrum")
    if joined_values[-1] >= LOWER - BOUNDARY_TOLERANCE or diagnostic_upper[0] <= (
        LOWER + BOUNDARY_TOLERANCE
    ):
        raise engine.SlurmRunError("spectra intersect the shared 0.98125 boundary")
    upper_mask = (diagnostic >= LOWER) & (diagnostic < UPPER)
    if (
        not math.isfinite(float(np.max(residual[upper_mask])))
        or np.max(residual[upper_mask]) > 1e-7
    ):
        raise engine.SlurmRunError("r3 upper diagnostic exceeds residual limit")
    return {
        **failed,
        "reason": "r3_quality_failure_with_certified_lower_r5_pair",
        "shared_boundary": LOWER,
        "lower_replacement_count": joined_values.size,
        "upper_diagnostic_count": diagnostic_upper.size,
        "spectral_match_max_abs": spectral_difference,
        "modal_match_max_abs": energy_difference,
    }


def configure_engine() -> None:
    engine.PREFIX = PREFIX
    engine.LOWER = LOWER
    engine.UPPER = UPPER
    engine.PARENT_PREFIX = PARENT_PREFIX
    engine.PARENT_RUN_ID = PARENT_RUN_ID
    engine.RUN_ID_PREFIX = RUN_ID_PREFIX
    engine.EXECUTION_PROTOCOL = "slurm_managed_node_isolated_v2"
    engine.validate_parent_lineage = validate_upper_release_lineage
    engine.acquire_global_v10k_lock = prior_r5.acquire_parallel_lock_bundle


def main(argv: list[str] | None = None) -> int:
    configure_engine()
    return engine.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
