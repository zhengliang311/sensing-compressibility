from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from scripts.revision import stage1_v10k_slurm_runner_r4 as runner


def build_parent_failure(monkeypatch: pytest.MonkeyPatch, root: Path) -> None:
    run_dir = root / ".slurm_runs/stage1_v10k" / runner.PARENT_RUN_ID
    staging = run_dir / "staging" / runner.PARENT_PREFIX
    staging.parent.mkdir(parents=True)
    (run_dir / "exit.json").write_text(
        json.dumps(
            {
                "run_id": runner.PARENT_RUN_ID,
                "slurm_job_id": runner.PARENT_SLURM_JOB_ID,
                "prefix": runner.PARENT_PREFIX,
                "status": "solver_failed",
                "reason": "solver_returncode_1",
                "exit_code": 1,
                "solver_returncode": 1,
                "interval": runner.PARENT_INTERVAL,
            }
        ),
        encoding="utf-8",
    )
    staging.with_suffix(".json").write_text(
        json.dumps(
            {
                "status": "quality_gate_failed",
                "interval": runner.PARENT_INTERVAL,
                "max_relative_residual_allowed": 1e-7,
                "relative_residual_max": 1.4e-7,
            }
        ),
        encoding="utf-8",
    )
    np.savez(staging.with_suffix(".npz"), relative_residual=np.array([1.4e-7]))
    Path(f"{staging}.time.txt").write_text("Exit status: 1\n", encoding="utf-8")
    claim = root / ".slurm_claims/stage1_v10k" / runner.PARENT_PREFIX
    claim.mkdir(parents=True)
    (claim / "claim.json").write_text("{}\n", encoding="utf-8")
    intent = root / ".slurm_submit_intents/stage1_v10k"
    intent.mkdir(parents=True)
    (intent / f"{runner.PARENT_PREFIX}.json").write_text("{}\n", encoding="utf-8")
    evidence = {
        "exit.json": run_dir / "exit.json",
        "staging.json": staging.with_suffix(".json"),
        "staging.npz": staging.with_suffix(".npz"),
        "staging.time": Path(f"{staging}.time.txt"),
    }
    monkeypatch.setattr(
        runner,
        "PARENT_EVIDENCE_HASHES",
        {name: runner.engine.v3.sha256_file(path) for name, path in evidence.items()},
    )


def test_r4_lower_half_identity_is_fresh_midpoint_child() -> None:
    assert runner.PREFIX == "all4_w10_09750000_09812500_recert_r4"
    assert runner.LOWER == 0.975
    assert runner.UPPER == 0.98125
    assert runner.UPPER == pytest.approx(sum(runner.PARENT_INTERVAL) / 2)
    assert runner.PARENT_PREFIX.endswith("_recert_r3")
    assert runner.RUN_ID_PREFIX.startswith("slot3_09750000_09812500_r4_")


def test_r4_lineage_accepts_only_consumed_unpublished_quality_failure(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    build_parent_failure(monkeypatch, tmp_path)

    payload = runner.validate_r3_failure_lineage(tmp_path)

    assert payload["status"] == "solver_failed"
    assert payload["slurm_job_id"] == "19122"


def test_r4_lineage_rejects_parent_publication(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    build_parent_failure(monkeypatch, tmp_path)
    complete = (
        tmp_path
        / ".slurm_claims/stage1_v10k"
        / runner.PARENT_PREFIX
        / "complete.json"
    )
    complete.write_text("{}\n", encoding="utf-8")

    with pytest.raises(runner.engine.SlurmRunError, match="publication state"):
        runner.validate_r3_failure_lineage(tmp_path)


def test_configure_engine_rebinds_only_fresh_scientific_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runner.engine, "PREFIX", "old")
    monkeypatch.setattr(runner.engine, "LOWER", -1.0)
    monkeypatch.setattr(runner.engine, "UPPER", -1.0)

    runner.configure_engine()

    assert runner.engine.PREFIX == runner.PREFIX
    assert runner.engine.LOWER == runner.LOWER
    assert runner.engine.UPPER == runner.UPPER
    assert runner.engine.validate_parent_lineage is runner.validate_r3_failure_lineage


def test_r4_launcher_pins_wrapper_engine_helper_solver_before_exec() -> None:
    root = Path(__file__).resolve().parents[1]
    launcher = (
        root / "scripts/revision/launch_stage1_v10k_slot3_slurm_r4.sh"
    ).read_text(encoding="utf-8")
    identities = {
        "WRAPPER_SHA256": root / "scripts/revision/stage1_v10k_slurm_runner_r4.py",
        "ENGINE_SHA256": root / "scripts/revision/stage1_v10k_slurm_runner_v1.py",
        "HELPER_SHA256": root / "scripts/revision/stage1_v10k_parallel_runner_v3.py",
        "SOLVER_SHA256": root / "scripts/revision/stage1_slepc_spectrum_slice.py",
    }
    exec_index = launcher.index('exec "$PYTHON"')
    for label, path in identities.items():
        digest = runner.engine.v3.sha256_file(path)
        assert f"readonly {label}={digest}" in launcher
        assert launcher.index(label) < exec_index
    assert launcher.count("sha256sum --check --strict") == 4
    assert "stage1_v10k_slurm_r4_20260920" in launcher
    assert "#SBATCH --cpus-per-task=24" in launcher
    assert "#SBATCH --mem=64G" in launcher
    assert "#SBATCH --dependency=singleton" in launcher
    assert "--exclusive" not in launcher
    assert "--hint" not in launcher

