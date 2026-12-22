"""Fresh r4 lower-half recovery using the reviewed Slurm execution engine."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import stage1_v10k_slurm_runner_v1 as engine

PREFIX = "all4_w10_09750000_09812500_recert_r4"
LOWER = 0.975
UPPER = 0.98125
PARENT_PREFIX = "all4_w10_09750000_09875000_recert_r3"
PARENT_RUN_ID = "slot3_09750000_09875000_r3_slurm_20260919T163121Z"
PARENT_SLURM_JOB_ID = "19122"
RUN_ID_PREFIX = "slot3_09750000_09812500_r4_slurm_"
PARENT_INTERVAL = [0.975, 0.9875]
PARENT_RESIDUAL_GATE = 1e-7
PARENT_EVIDENCE_HASHES = {
    "exit.json": "1723d4d9ca966d5ea0bf3179705419c195aeb0a542ca79fcb22e6f91593b14f5",
    "staging.json": "2d174edd07191e7e1c69ce193cb661a211b79bfb366232b90599139c039007d7",
    "staging.npz": "b79b6dc8e79a242df81660c581f2ef0f7adff27bb193aa49cd3610ba3b70719b",
    "staging.time": "2b2b53e80c31b1be9e0530af5969e693716f5ac57ab7f0ac084bb8c20641852b",
}


def validate_r3_failure_lineage(root: Path) -> dict[str, object]:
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
            raise engine.SlurmRunError(f"missing r3 failure evidence: {path}")
        actual = engine.v3.sha256_file(path)
        if actual != PARENT_EVIDENCE_HASHES[name]:
            raise engine.SlurmRunError(
                f"r3 failure evidence differs for {name}: {actual}"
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
                f"r3 terminal lineage mismatch {key}: {exit_payload.get(key)!r}"
            )
    if [float(value) for value in exit_payload.get("interval", [])] != PARENT_INTERVAL:
        raise engine.SlurmRunError("r3 terminal interval differs from consumed parent")

    metadata = json.loads(evidence["staging.json"].read_text(encoding="utf-8"))
    if metadata.get("status") != "quality_gate_failed":
        raise engine.SlurmRunError("r3 staging result is not a quality-gate failure")
    if [float(value) for value in metadata.get("interval", [])] != PARENT_INTERVAL:
        raise engine.SlurmRunError("r3 staging interval differs from consumed parent")
    if float(metadata.get("max_relative_residual_allowed", math.nan)) != (
        PARENT_RESIDUAL_GATE
    ):
        raise engine.SlurmRunError("r3 residual gate differs")
    recorded_max = float(metadata.get("relative_residual_max", math.nan))
    if not math.isfinite(recorded_max) or recorded_max <= PARENT_RESIDUAL_GATE:
        raise engine.SlurmRunError("r3 staging result does not prove residual failure")
    with np.load(evidence["staging.npz"], allow_pickle=False) as arrays:
        residual = np.asarray(arrays["relative_residual"], dtype=np.float64)
    if residual.size <= 0 or not np.all(np.isfinite(residual)):
        raise engine.SlurmRunError("r3 residual evidence is empty or non-finite")
    actual_max = float(np.max(residual))
    if not math.isclose(actual_max, recorded_max, rel_tol=1e-12, abs_tol=1e-15):
        raise engine.SlurmRunError("r3 residual metadata differs from diagnostic NPZ")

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
        raise engine.SlurmRunError(f"consumed r3 failure has publication state: {existing}")
    required_consumption = (
        root / ".slurm_claims/stage1_v10k" / PARENT_PREFIX / "claim.json",
        root / ".slurm_submit_intents/stage1_v10k" / f"{PARENT_PREFIX}.json",
    )
    missing = [str(path) for path in required_consumption if not path.is_file()]
    if missing:
        raise engine.SlurmRunError(f"r3 consumed identity is incomplete: {missing}")
    return exit_payload


def configure_engine() -> None:
    engine.PREFIX = PREFIX
    engine.LOWER = LOWER
    engine.UPPER = UPPER
    engine.PARENT_PREFIX = PARENT_PREFIX
    engine.PARENT_RUN_ID = PARENT_RUN_ID
    engine.RUN_ID_PREFIX = RUN_ID_PREFIX
    engine.validate_parent_lineage = validate_r3_failure_lineage


def main(argv: list[str] | None = None) -> int:
    configure_engine()
    return engine.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
