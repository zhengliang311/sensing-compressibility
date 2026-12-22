from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from scripts.revision.verify_submission_evidence_contract import validate_stage2


def stage2_rows() -> pd.DataFrame:
    rows = []
    variants = (("none", 0), ("none", 8), ("stage1", 8))
    for graph_mode, node_dim in variants:
        for seed in range(5):
            rows.append({
                "scale_id": "pems_d4_us101_L0",
                "selection_method": "stage1_guided_gsp_qr",
                "seed": seed,
                "k": 135,
                "graph_mode": graph_mode,
                "node_embedding_dim": node_dim,
                "graph_prior_contract": "stage2_train_only_multilayer_v1",
                "graph_fingerprint": "a" * 64,
                "selection_fingerprint": "b" * 64,
                "test_r2_original_nonlinear_pooled_unsel": 0.8,
                "test_mae_original_unsel": 1.0,
                "test_rmse_original_unsel": 2.0,
            })
    return pd.DataFrame(rows)


def write(path: Path, frame: pd.DataFrame) -> None:
    frame.to_csv(path, index=False)


def test_stage2_evidence_accepts_complete_five_seed_factorial(tmp_path: Path) -> None:
    path = tmp_path / "results.csv"
    write(path, stage2_rows())
    validate_stage2([path], allow_partial=True)


def test_stage2_evidence_rejects_changed_sensor_set(tmp_path: Path) -> None:
    frame = stage2_rows()
    frame.loc[0, "selection_fingerprint"] = "c" * 64
    path = tmp_path / "results.csv"
    write(path, frame)
    with pytest.raises(ValueError, match="different sensor sets"):
        validate_stage2([path], allow_partial=True)


def test_stage2_evidence_rejects_missing_decoder_seed(tmp_path: Path) -> None:
    frame = stage2_rows()
    frame = frame[~((frame["graph_mode"] == "stage1") & (frame["seed"] == 4))]
    path = tmp_path / "results.csv"
    write(path, frame)
    with pytest.raises(ValueError, match="expected"):
        validate_stage2([path], allow_partial=True)
