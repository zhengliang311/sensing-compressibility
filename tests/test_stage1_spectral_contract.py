from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "revision" / "stage1_fullscale_sweep.py"
SPEC = importlib.util.spec_from_file_location("stage1_fullscale_sweep_contract", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
s1 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(s1)


def test_truncated_spectrum_uses_full_lifted_parseval_energy() -> None:
    X = np.array([[1.0, 0.0, 1.0]])
    U = np.eye(3)[:, :2]
    modal, total = s1.spectral_energy_from_evecs(X, U, layer_count=1)

    assert np.isclose(modal.sum(), 1.0)
    assert np.isclose(total, 2.0)

    ranks, resolved, captured = s1.projector_effective_bandwidths(
        np.array([0.0, 1.0]),
        modal,
        total,
        spectrum_complete=False,
    )
    assert np.isclose(captured, 0.5)
    assert ranks[0.05] == 2
    assert not resolved[0.05]


def test_repeated_eigenvalue_is_evaluated_as_one_projector_block() -> None:
    evals = np.array([0.0, 1.0, 1.0, 2.0])
    modal = np.array([0.94, 0.02, 0.02, 0.02])
    ranks, resolved, captured = s1.projector_effective_bandwidths(
        evals,
        modal,
        total_energy=1.0,
        spectrum_complete=True,
    )

    assert np.isclose(captured, 1.0)
    assert ranks[0.05] == 3
    assert resolved[0.05]


def test_lifted_signal_energy_scales_with_layer_count() -> None:
    X = np.array([[2.0, -1.0], [0.5, 3.0]])
    U = np.eye(4)
    modal, total = s1.spectral_energy_from_evecs(X, U, layer_count=2)

    assert np.isclose(modal.sum(), total)
    assert np.isclose(total, 2.0 * np.square(X).sum())
