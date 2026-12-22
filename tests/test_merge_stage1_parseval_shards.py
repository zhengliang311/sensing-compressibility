from __future__ import annotations

import csv
from pathlib import Path

import pytest

from scripts.revision.merge_stage1_parseval_shards import merge_rows
from scripts.revision.stage1_fullscale_sweep import SPECTRAL_CONTRACT


def write_rows(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def row(modes: int, rho: float, contract: str = SPECTRAL_CONTRACT) -> dict[str, str]:
    return {
        "system": "traffic",
        "scale_id": "example",
        "N": "10",
        "T": "100",
        "subset": "L1+L2",
        "subset_size": "2",
        "omega": "5",
        "n_modes_max": str(modes),
        "spectral_contract": contract,
        "captured_energy_fraction": str(rho),
        "rho@0.05": str(rho),
        "k_star@0.05": "2",
    }


def test_merge_prefers_larger_eigenspace(tmp_path: Path) -> None:
    low, high = tmp_path / "low.csv", tmp_path / "high.csv"
    write_rows(low, [row(800, 0.8)])
    write_rows(high, [row(3200, 0.9)])
    merged = merge_rows([low, high])
    assert len(merged) == 1
    assert merged[0]["n_modes_max"] == "3200"
    assert merged[0]["rho@0.05"] == "0.9"


def test_merge_rejects_mixed_spectral_contracts(tmp_path: Path) -> None:
    path = tmp_path / "legacy.csv"
    write_rows(path, [row(800, 0.8, contract="truncated_energy")])
    with pytest.raises(ValueError, match="expected"):
        merge_rows([path])


def test_merge_rejects_conflicting_equal_mode_duplicates(tmp_path: Path) -> None:
    first, second = tmp_path / "first.csv", tmp_path / "second.csv"
    write_rows(first, [row(800, 0.8)])
    write_rows(second, [row(800, 0.81)])
    with pytest.raises(ValueError, match="non-equivalent duplicate"):
        merge_rows([first, second])
