from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from scripts.revision import stage1_v10k_slurm_runner_r4_upper as runner


def build_diagnostic(
    monkeypatch: pytest.MonkeyPatch,
    root: Path,
    *,
    upper_start: float = 0.981321758972615,
    upper_residual: float = 5.7e-9,
) -> None:
    lower = np.linspace(0.9750139, 0.9780691, 63)
    middle = np.linspace(0.9781340, 0.9812289, 66)
    upper = np.linspace(upper_start, 0.9874919, 138)
    eigenvalues = np.concatenate((lower, middle, upper))
    residual = np.full(267, 8e-10)
    residual[:5] = 1.2e-7
    residual[129:] = upper_residual
    staging = (
        root / ".slurm_runs/stage1_v10k" / runner.PARENT_RUN_ID / "staging" / runner.PARENT_PREFIX
    )
    staging.parent.mkdir(parents=True)
    np.savez(
        staging.with_suffix(".npz"),
        eigenvalues=eigenvalues,
        modal_energy=np.ones(267),
        relative_residual=residual,
    )
    monkeypatch.setattr(
        runner.failed_r3,
        "validate_r3_failure_lineage",
        lambda _root: {"status": "solver_failed"},
    )

    def child(_root: Path, contract: dict[str, object]) -> tuple[np.ndarray, np.ndarray]:
        if contract["prefix"] == runner.LOWER_CHILD["prefix"]:
            return lower, np.ones(63)
        return middle, np.ones(66)

    monkeypatch.setattr(runner, "_published_child", child)


def test_upper_release_accepts_reconciled_r5_pair(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    build_diagnostic(monkeypatch, tmp_path)
    payload = runner.validate_upper_release_lineage(tmp_path)
    assert payload["lower_replacement_count"] == 129
    assert payload["upper_diagnostic_count"] == 138
    assert payload["shared_boundary"] == 0.98125


def test_upper_release_rejects_shared_boundary_intrusion(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    build_diagnostic(monkeypatch, tmp_path, upper_start=0.981250005)
    with pytest.raises(runner.engine.SlurmRunError, match="shared 0.98125 boundary"):
        runner.validate_upper_release_lineage(tmp_path)


def test_upper_release_rejects_upper_diagnostic_residual_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    build_diagnostic(monkeypatch, tmp_path, upper_residual=1.1e-7)
    with pytest.raises(runner.engine.SlurmRunError, match="not confined below"):
        runner.validate_upper_release_lineage(tmp_path)


def test_launcher_pins_all_execution_sources_and_resources() -> None:
    root = Path(__file__).resolve().parents[1]
    launcher = (root / "scripts/revision/launch_stage1_v10k_slot3_slurm_r4_upper.sh").read_text(
        encoding="utf-8"
    )
    identities = {
        "WRAPPER_SHA256": "stage1_v10k_slurm_runner_r4_upper.py",
        "R4_LINEAGE_SHA256": "stage1_v10k_slurm_runner_r4.py",
        "R5_LINEAGE_SHA256": "stage1_v10k_slurm_runner_r5_upper.py",
        "ENGINE_SHA256": "stage1_v10k_slurm_runner_v1.py",
        "HELPER_SHA256": "stage1_v10k_parallel_runner_v3.py",
        "SOLVER_SHA256": "stage1_slepc_spectrum_slice.py",
    }
    for label, filename in identities.items():
        digest = runner.engine.v3.sha256_file(root / "scripts/revision" / filename)
        assert f"readonly {label}={digest}" in launcher
    assert launcher.count("sha256sum --check --strict") == len(identities)
    assert "#SBATCH --cpus-per-task=24" in launcher
    assert "#SBATCH --mem=64G" in launcher
    assert "#SBATCH --time=1-00:00:00" in launcher
    assert "#SBATCH --dependency=singleton" in launcher
