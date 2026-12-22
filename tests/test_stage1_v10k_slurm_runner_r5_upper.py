from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from scripts.revision import stage1_v10k_slurm_runner_r5_upper as runner


def build_release_lineage(
    monkeypatch: pytest.MonkeyPatch,
    root: Path,
    *,
    first_upper: float = 0.9781340109910466,
) -> None:
    lower_diagnostic = np.linspace(0.97501, 0.9780691624241095, 63)
    upper_diagnostic = np.linspace(first_upper, 0.98124, 66)
    parent_eigenvalues = np.concatenate((lower_diagnostic, upper_diagnostic))
    parent_residual = np.full(parent_eigenvalues.size, 8.0e-10)
    parent_residual[5:7] = (1.2031422414026325e-7, 1.1920358660651088e-7)

    parent_dir = root / ".slurm_runs/stage1_v10k" / runner.PARENT_RUN_ID
    parent_staging = parent_dir / "staging" / runner.PARENT_PREFIX
    parent_staging.parent.mkdir(parents=True)
    (parent_dir / "exit.json").write_text(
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
    parent_staging.with_suffix(".json").write_text(
        json.dumps(
            {
                "status": "quality_gate_failed",
                "interval": runner.PARENT_INTERVAL,
                "max_relative_residual_allowed": 1e-7,
                "relative_residual_max": float(np.max(parent_residual)),
            }
        ),
        encoding="utf-8",
    )
    np.savez(
        parent_staging.with_suffix(".npz"),
        eigenvalues=parent_eigenvalues,
        relative_residual=parent_residual,
    )
    Path(f"{parent_staging}.time.txt").write_text("Exit status: 1\n", encoding="utf-8")
    parent_claim = root / ".slurm_claims/stage1_v10k" / runner.PARENT_PREFIX
    parent_claim.mkdir(parents=True)
    (parent_claim / "claim.json").write_text("{}\n", encoding="utf-8")
    intent_dir = root / ".slurm_submit_intents/stage1_v10k"
    intent_dir.mkdir(parents=True)
    (intent_dir / f"{runner.PARENT_PREFIX}.json").write_text("{}\n", encoding="utf-8")
    parent_evidence = {
        "exit.json": parent_dir / "exit.json",
        "staging.json": parent_staging.with_suffix(".json"),
        "staging.npz": parent_staging.with_suffix(".npz"),
        "staging.time": Path(f"{parent_staging}.time.txt"),
    }
    monkeypatch.setattr(
        runner,
        "PARENT_EVIDENCE_HASHES",
        {name: runner.engine.v3.sha256_file(path) for name, path in parent_evidence.items()},
    )

    dependency_base = root / runner.engine.RESULT_DIR_REL / runner.DEPENDENCY_PREFIX
    dependency_base.parent.mkdir(parents=True)
    dependency_files = {
        "json": dependency_base.with_suffix(".json"),
        "npz": dependency_base.with_suffix(".npz"),
        "time": Path(f"{dependency_base}.time.txt"),
    }
    dependency_files["json"].write_text("{}\n", encoding="utf-8")
    np.savez(
        dependency_files["npz"],
        eigenvalues=lower_diagnostic + 5.0e-11,
        relative_residual=np.full(lower_diagnostic.size, 2.0e-9),
    )
    dependency_files["time"].write_text("Exit status: 0\n", encoding="utf-8")
    dependency_hashes = {
        name: runner.engine.v3.sha256_file(path) for name, path in dependency_files.items()
    }
    monkeypatch.setattr(runner, "DEPENDENCY_RESULT_HASHES", dependency_hashes)
    monkeypatch.setattr(
        runner.engine.v3,
        "validate_staged_result",
        lambda *_args: {"n_eigenpairs": runner.DEPENDENCY_EIGENPAIR_COUNT},
    )

    dependency_dir = root / ".slurm_runs/stage1_v10k" / runner.DEPENDENCY_RUN_ID
    dependency_dir.mkdir(parents=True)
    terminal = {
        "run_id": runner.DEPENDENCY_RUN_ID,
        "slurm_job_id": runner.DEPENDENCY_SLURM_JOB_ID,
        "prefix": runner.DEPENDENCY_PREFIX,
        "status": "complete",
        "reason": "scientific_result_published",
        "exit_code": 0,
        "solver_returncode": 0,
        "interval": runner.DEPENDENCY_INTERVAL,
    }
    (dependency_dir / "exit.json").write_text(json.dumps(terminal), encoding="utf-8")
    publication = {
        "state": "COMPLETED",
        "run_id": runner.DEPENDENCY_RUN_ID,
        "slurm_job_id": runner.DEPENDENCY_SLURM_JOB_ID,
        "prefix": runner.DEPENDENCY_PREFIX,
        "interval": runner.DEPENDENCY_INTERVAL,
        "json_published_last": True,
        "sha256": dependency_hashes,
    }
    (dependency_dir / "published.json").write_text(json.dumps(publication), encoding="utf-8")
    dependency_claim = root / ".slurm_claims/stage1_v10k" / runner.DEPENDENCY_PREFIX
    dependency_claim.mkdir(parents=True)
    (dependency_claim / "complete.json").write_text(json.dumps(publication), encoding="utf-8")
    (intent_dir / f"{runner.DEPENDENCY_PREFIX}.json").write_text("{}\n", encoding="utf-8")


def test_upper_identity_is_second_r5_child() -> None:
    assert runner.PREFIX == "all4_w10_09781250_09812500_recert_r5"
    assert [runner.LOWER, runner.UPPER] == [0.978125, 0.98125]
    assert runner.DEPENDENCY_PREFIX == "all4_w10_09750000_09781250_recert_r5"
    assert runner.DEPENDENCY_SLURM_JOB_ID == "19146"
    assert runner.PARENT_PREFIX.endswith("_recert_r4")


def test_upper_release_accepts_lower_success_and_clear_boundary(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    build_release_lineage(monkeypatch, tmp_path)

    payload = runner.validate_upper_release_lineage(tmp_path)

    assert payload["dependency_prefix"] == runner.DEPENDENCY_PREFIX
    assert payload["shared_boundary"] == runner.LOWER
    assert payload["spectral_match_max_abs"] < runner.SPECTRAL_MATCH_ATOL


def test_upper_release_rejects_parent_diagnostic_at_boundary(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    build_release_lineage(
        monkeypatch,
        tmp_path,
        first_upper=runner.LOWER + runner.BOUNDARY_TOLERANCE / 2,
    )

    with pytest.raises(runner.engine.SlurmRunError, match="intersects shared boundary"):
        runner.validate_upper_release_lineage(tmp_path)


def test_upper_release_rejects_incomplete_lower_publication(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    build_release_lineage(monkeypatch, tmp_path)
    complete = tmp_path / ".slurm_claims/stage1_v10k" / runner.DEPENDENCY_PREFIX / "complete.json"
    complete.unlink()

    with pytest.raises(runner.engine.SlurmRunError, match="publication is incomplete"):
        runner.validate_upper_release_lineage(tmp_path)


def test_configure_engine_rebinds_upper_science_lineage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runner.engine, "PREFIX", "old")
    monkeypatch.setattr(runner.engine, "EXECUTION_PROTOCOL", "old")

    runner.configure_engine()

    assert runner.engine.PREFIX == runner.PREFIX
    assert runner.engine.LOWER == runner.LOWER
    assert runner.engine.UPPER == runner.UPPER
    assert runner.engine.PARENT_PREFIX == runner.PARENT_PREFIX
    assert runner.engine.PARENT_RUN_ID == runner.PARENT_RUN_ID
    assert runner.engine.validate_parent_lineage is runner.validate_upper_release_lineage
    assert runner.engine.acquire_global_v10k_lock is runner.acquire_parallel_lock_bundle
    assert runner.engine.EXECUTION_PROTOCOL == "slurm_managed_node_isolated_v2"


def test_upper_launcher_pins_code_and_resources() -> None:
    root = Path(__file__).resolve().parents[1]
    launcher = (root / "scripts/revision/launch_stage1_v10k_slot3_slurm_r5_upper.sh").read_text(
        encoding="utf-8"
    )
    identities = {
        "WRAPPER_SHA256": root / "scripts/revision/stage1_v10k_slurm_runner_r5_upper.py",
        "ENGINE_SHA256": root / "scripts/revision/stage1_v10k_slurm_runner_v1.py",
        "HELPER_SHA256": root / "scripts/revision/stage1_v10k_parallel_runner_v3.py",
        "SOLVER_SHA256": root / "scripts/revision/stage1_slepc_spectrum_slice.py",
    }
    exec_index = launcher.index('exec "$PYTHON"')
    for label, path in identities.items():
        digest = runner.engine.v3.sha256_file(path)
        assert f"readonly {label}={digest}" in launcher
        assert launcher.index(label) < exec_index
    assert "#SBATCH --job-name=s1-v10k-p0978125" in launcher
    assert "#SBATCH --cpus-per-task=24" in launcher
    assert "#SBATCH --mem=64G" in launcher
    assert "#SBATCH --time=1-00:00:00" in launcher
    assert "#SBATCH --dependency=singleton" in launcher
    assert "--exclusive" not in launcher
