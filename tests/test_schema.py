"""Basic HDF5 schema round-trip test."""

from __future__ import annotations

from pathlib import Path

import h5py
import numpy as np
import pytest

from sensingcompress.data.schema import SCHEMA_VERSION, validate


def _write_valid_file(path: Path, N: int = 5, T: int = 10, d: int = 2) -> None:
    with h5py.File(path, "w") as f:
        f.attrs["schema_version"] = SCHEMA_VERSION
        f.attrs["system"] = "traffic"
        f.attrs["region"] = "PeMS/D4"
        f.create_dataset("X", data=np.zeros((N, T, d), dtype=np.float32))
        f.create_dataset("mask", data=np.ones((N, T), dtype=bool))
        f.create_dataset("time", data=np.arange(T, dtype=np.int64))
        f.create_dataset("graph/physical", data=np.zeros((N, N), dtype=np.float32))
        f.create_dataset("graph/correlation", data=np.zeros((N, N), dtype=np.float32))
        f.create_dataset("metadata/node_id", data=np.array([f"n{i}".encode() for i in range(N)]))
        f.create_dataset("metadata/lat", data=np.zeros(N, dtype=np.float32))
        f.create_dataset("metadata/lon", data=np.zeros(N, dtype=np.float32))
        f.create_dataset(
            "metadata/sensor_type", data=np.array([b"detector"] * N)
        )


def test_valid_file_passes(tmp_path: Path):
    p = tmp_path / "ok.h5"
    _write_valid_file(p)
    validate(p)  # should not raise


def test_missing_dataset_raises(tmp_path: Path):
    p = tmp_path / "bad.h5"
    _write_valid_file(p)
    with h5py.File(p, "a") as f:
        del f["X"]
    with pytest.raises(ValueError, match="missing dataset: X"):
        validate(p)


def test_wrong_schema_version_raises(tmp_path: Path):
    p = tmp_path / "bad_version.h5"
    _write_valid_file(p)
    with h5py.File(p, "a") as f:
        f.attrs["schema_version"] = "0.0"
    with pytest.raises(ValueError, match="schema_version mismatch"):
        validate(p)
