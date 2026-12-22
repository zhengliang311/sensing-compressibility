"""Unified HDF5 data schema for all five infrastructure systems."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import h5py

SCHEMA_VERSION = "1.0"

System = Literal["traffic", "grid", "water", "air", "eco"]

REQUIRED_DATASETS = {
    "X": "(N, T, d) float32 — spatio-temporal tensor",
    "mask": "(N, T) bool — original missing mask (True = observed)",
    "time": "(T,) int64 — unix seconds UTC",
}

REQUIRED_GRAPHS = ["graph/physical", "graph/correlation"]
OPTIONAL_GRAPHS = ["graph/mi", "graph/granger", "graph/temporal"]

REQUIRED_METADATA = [
    "metadata/node_id",
    "metadata/lat",
    "metadata/lon",
    "metadata/sensor_type",
]

REQUIRED_ATTRS = ["schema_version", "system", "region"]


def validate(h5_path: str | Path) -> None:
    """Raise ValueError if file does not conform to schema v1.0."""
    errors: list[str] = []
    with h5py.File(h5_path, "r") as f:
        for a in REQUIRED_ATTRS:
            if a not in f.attrs:
                errors.append(f"missing root attribute: {a}")
        if f.attrs.get("schema_version") != SCHEMA_VERSION:
            errors.append(
                f"schema_version mismatch: got {f.attrs.get('schema_version')!r}, "
                f"expected {SCHEMA_VERSION!r}"
            )
        for ds in REQUIRED_DATASETS:
            if ds not in f:
                errors.append(f"missing dataset: {ds}")
        for g in REQUIRED_GRAPHS:
            if g not in f:
                errors.append(f"missing graph: {g}")
        for m in REQUIRED_METADATA:
            if m not in f:
                errors.append(f"missing metadata: {m}")
        if "X" in f and "mask" in f:
            N, T = f["X"].shape[0], f["X"].shape[1]
            if tuple(f["mask"].shape) != (N, T):
                errors.append(
                    f"mask shape {tuple(f['mask'].shape)} != X[:, :, 0] shape ({N}, {T})"
                )
    if errors:
        raise ValueError("Schema validation failed:\n  " + "\n  ".join(errors))
