from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from scripts.revision import stage1_v10k_slurm_runner_r5 as runner


def build_parent_failure(
    monkeypatch: pytest.MonkeyPatch,
    root: Path,
    *,
    bad_eigenvalues: tuple[float, ...] = (0.9761, 0.9765),
) -> None:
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
    residual = np.full(len(bad_eigenvalues), 1.2e-7)
    staging.with_suffix(".json").write_text(
        json.dumps(
            {
                "status": "quality_gate_failed",
                "interval": runner.PARENT_INTERVAL,
                "max_relative_residual_allowed": 1e-7,
                "relative_residual_max": 1.2e-7,
            }
        ),
        encoding="utf-8",
    )
    np.savez(
        staging.with_suffix(".npz"),
        eigenvalues=np.asarray(bad_eigenvalues),
        relative_residual=residual,
    )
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


def test_r5_identity_is_failed_r4_lower_grandchild() -> None:
    assert runner.PREFIX == "all4_w10_09750000_09781250_recert_r5"
    assert runner.LOWER == 0.975
    assert runner.UPPER == 0.978125
    assert runner.UPPER == pytest.approx(sum(runner.PARENT_INTERVAL) / 2)
    assert runner.PARENT_PREFIX.endswith("_recert_r4")
    assert runner.PARENT_SLURM_JOB_ID == "19140"


def test_r5_lineage_accepts_only_localized_r4_failure(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    build_parent_failure(monkeypatch, tmp_path)

    payload = runner.validate_r4_failure_lineage(tmp_path)

    assert payload["status"] == "solver_failed"
    assert payload["slurm_job_id"] == "19140"


def test_r5_lineage_rejects_exceedance_outside_selected_child(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    build_parent_failure(monkeypatch, tmp_path, bad_eigenvalues=(0.9761, 0.9790))

    with pytest.raises(runner.engine.SlurmRunError, match="not confined"):
        runner.validate_r4_failure_lineage(tmp_path)


def test_r5_lineage_rejects_parent_publication(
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
        runner.validate_r4_failure_lineage(tmp_path)


def test_configure_engine_rebinds_science_lineage_and_parallel_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runner.engine, "PREFIX", "old")
    monkeypatch.setattr(runner.engine, "EXECUTION_PROTOCOL", "old")

    runner.configure_engine()

    assert runner.engine.PREFIX == runner.PREFIX
    assert runner.engine.LOWER == runner.LOWER
    assert runner.engine.UPPER == runner.UPPER
    assert runner.engine.validate_parent_lineage is runner.validate_r4_failure_lineage
    assert runner.engine.acquire_global_v10k_lock is runner.acquire_parallel_lock_bundle
    assert runner.engine.EXECUTION_PROTOCOL == "slurm_managed_node_isolated_v2"


def test_r5_launcher_pins_code_and_serializes_only_its_family() -> None:
    root = Path(__file__).resolve().parents[1]
    launcher = (
        root / "scripts/revision/launch_stage1_v10k_slot3_slurm_r5.sh"
    ).read_text(encoding="utf-8")
    identities = {
        "WRAPPER_SHA256": root / "scripts/revision/stage1_v10k_slurm_runner_r5.py",
        "ENGINE_SHA256": root / "scripts/revision/stage1_v10k_slurm_runner_v1.py",
        "HELPER_SHA256": root / "scripts/revision/stage1_v10k_parallel_runner_v3.py",
        "SOLVER_SHA256": root / "scripts/revision/stage1_slepc_spectrum_slice.py",
    }
    exec_index = launcher.index('exec "$PYTHON"')
    for label, path in identities.items():
        digest = runner.engine.v3.sha256_file(path)
        assert f"readonly {label}={digest}" in launcher
        assert launcher.index(label) < exec_index
    assert "#SBATCH --job-name=s1-v10k-p0975" in launcher
    assert "#SBATCH --dependency=singleton" in launcher
    assert "--exclusive" not in launcher
    assert "stage1_v10k_slurm_r5_20260923" in launcher
