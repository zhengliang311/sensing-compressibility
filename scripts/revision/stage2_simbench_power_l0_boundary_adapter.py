"""Prepare the formal SimBench L0 Stage-2 temporal boundary.

The source is the existing full-year SimBench voltage cache.  This adapter
uses only ``X_raw`` and the static electrical topology: the cache's
full-window-centred signal and all full-window data-driven graph layers are
deliberately excluded.  The fixed chronological split is 21,082 training,
3,514 validation and 10,540 future observations.  Per-bus centring and scaling
are fitted on the training partition and then frozen.

The default command validates the cache and prints a read-only plan.  ``--write``
requires an explicit output directory and is accepted only on node001--node006.
It creates ``training_graph_input``, ``validation_visible`` and
``sealed_future_preparatory`` without overwriting an existing path.  Numeric
payloads precede their manifests and ``complete.json`` is published last.
No graph fit, detector placement, model training or future evaluation occurs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pickle
import socket
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import scipy.sparse as sp

REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_RELATIVE_PATH = Path(
    "data/path_b_cache_external/simbench_power_L0_15min_vm_pu_N1942_T35136.pkl"
)
DEFAULT_CACHE = REPO_ROOT / SOURCE_RELATIVE_PATH
CONTRACT = "stage2_simbench_power_l0_boundary_v1"


class BoundaryError(RuntimeError):
    """The fixed SimBench source or requested publication is invalid."""


class PartialPublicationError(BoundaryError):
    """A new output root was created but publication did not finish."""


@dataclass(frozen=True, slots=True)
class BoundarySpec:
    scale_id: str
    simbench_code: str
    row_count: int
    bus_count: int
    train_rows: int
    validation_rows: int
    future_rows: int
    sampling_seconds: int
    first_timestamp: str
    last_timestamp: str

    @property
    def validation_stop(self) -> int:
        return self.train_rows + self.validation_rows


SIMBENCH_L0 = BoundarySpec(
    scale_id="simbench_power_L0",
    simbench_code="1-HVMV-mixed-all-0-sw",
    row_count=35_136,
    bus_count=1_942,
    train_rows=21_082,
    validation_rows=3_514,
    future_rows=10_540,
    sampling_seconds=900,
    first_timestamp="2016-01-01T00:00:00",
    last_timestamp="2016-12-31T23:45:00",
)


@dataclass(frozen=True, slots=True)
class PreparedBoundary:
    source_path: Path
    bus_ids: np.ndarray
    timestamps_us: np.ndarray
    physical_topology: sp.csr_matrix
    train_voltage_pu: np.ndarray
    validation_voltage_pu: np.ndarray
    future_voltage_pu: np.ndarray
    train_model_input_z: np.ndarray
    validation_model_input_z: np.ndarray
    future_model_input_z: np.ndarray
    train_center_voltage_pu: np.ndarray
    train_scale_voltage_pu: np.ndarray


def canonical_json_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def _manifest(payload: Mapping[str, Any]) -> dict[str, Any]:
    result = dict(payload)
    result["manifest_sha256"] = hashlib.sha256(canonical_json_bytes(result)).hexdigest()
    return result


def _array_sha256(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value)
    digest = hashlib.sha256()
    digest.update(array.dtype.str.encode("ascii"))
    digest.update(canonical_json_bytes(list(array.shape)))
    digest.update(memoryview(array).cast("B"))
    return digest.hexdigest()


def _sparse_sha256(value: sp.csr_matrix) -> str:
    digest = hashlib.sha256()
    digest.update(canonical_json_bytes(list(value.shape)))
    for array in (value.indptr, value.indices, value.data):
        digest.update(_array_sha256(np.asarray(array)).encode("ascii"))
    return digest.hexdigest()


def _array_record(directory: str, name: str, value: np.ndarray) -> dict[str, Any]:
    return {
        "path": f"{directory}/{name}",
        "shape": list(value.shape),
        "dtype": value.dtype.str,
        "semantic_sha256": _array_sha256(value),
    }


def _topology_record(value: sp.csr_matrix) -> dict[str, Any]:
    return {
        "path": "training_graph_input/physical_topology.npz",
        "format": "scipy_csr_npz",
        "shape": list(value.shape),
        "nnz": int(value.nnz),
        "semantic_sha256": _sparse_sha256(value),
    }


def _timestamps_us(value: object, spec: BoundarySpec) -> np.ndarray:
    try:
        timestamps = np.asarray(value).astype("datetime64[us]").astype(np.int64)
    except (TypeError, ValueError) as exc:
        raise BoundaryError("cache dates cannot be represented at microsecond resolution") from exc
    timestamps = np.ascontiguousarray(timestamps)
    if timestamps.shape != (spec.row_count,):
        raise BoundaryError("cache dates do not match the fixed full-year row axis")
    step_us = spec.sampling_seconds * 1_000_000
    if np.any(np.diff(timestamps) != step_us):
        raise BoundaryError("cache dates are not the fixed regular 15-minute chronology")
    expected_first = np.datetime64(spec.first_timestamp, "us").astype(np.int64)
    expected_last = np.datetime64(spec.last_timestamp, "us").astype(np.int64)
    if int(timestamps[0]) != int(expected_first) or int(timestamps[-1]) != int(expected_last):
        raise BoundaryError("cache date range differs from the formal 2016 SimBench horizon")
    return timestamps


def _bus_ids(cache: Mapping[str, Any], spec: BoundarySpec) -> np.ndarray:
    raw = np.asarray(cache["bus_ids"])
    if raw.dtype.kind not in "iu" or raw.shape != (spec.bus_count,):
        raise BoundaryError("cache bus_ids do not match the fixed 1,942-bus universe")
    ids = np.ascontiguousarray(raw, dtype=np.int64)
    if len(np.unique(ids)) != spec.bus_count or np.any(np.diff(ids) <= 0):
        raise BoundaryError("cache bus_ids are not unique ascending numeric identifiers")
    coords = cache["coords"]
    try:
        coordinate_ids = np.asarray(coords["bus_id"], dtype=np.int64)
    except (KeyError, TypeError, ValueError) as exc:
        raise BoundaryError("cache coords do not expose the aligned bus_id axis") from exc
    if coordinate_ids.shape != ids.shape or not np.array_equal(coordinate_ids, ids):
        raise BoundaryError("cache coords and bus_ids are not aligned")
    return ids


def _physical_topology(cache: Mapping[str, Any], spec: BoundarySpec) -> sp.csr_matrix:
    matrices: list[sp.csr_matrix] = []
    for key in ("W_road", "W_dist"):
        source = cache[key]
        if not sp.issparse(source):
            raise BoundaryError(f"cache {key} is not a sparse electrical topology")
        matrix = source.tocsr().astype(np.float64)
        matrix.sum_duplicates()
        matrix.sort_indices()
        matrix.eliminate_zeros()
        if matrix.shape != (spec.bus_count, spec.bus_count):
            raise BoundaryError(f"cache {key} shape differs from the bus universe")
        if not np.all(np.isfinite(matrix.data)) or np.any(matrix.data < 0.0):
            raise BoundaryError(f"cache {key} contains an invalid edge weight")
        if np.any(matrix.diagonal() != 0.0):
            raise BoundaryError(f"cache {key} contains a self edge")
        asymmetry = matrix - matrix.T
        if asymmetry.nnz and float(np.max(np.abs(asymmetry.data))) > 1e-12:
            raise BoundaryError(f"cache {key} is not symmetric")
        matrices.append(matrix)
    difference = matrices[0] - matrices[1]
    difference.eliminate_zeros()
    if difference.nnz:
        raise BoundaryError("cache W_road and W_dist do not encode the same SimBench topology")
    return matrices[0]


def prepare_boundary(
    cache: Mapping[str, Any],
    *,
    source_path: Path,
    spec: BoundarySpec = SIMBENCH_L0,
) -> PreparedBoundary:
    """Validate the existing cache and derive the fixed train/validation/future views."""

    if spec.train_rows + spec.validation_rows + spec.future_rows != spec.row_count:
        raise BoundaryError("fixed split counts do not sum to the source horizon")
    required = {
        "X_raw",
        "X",
        "dates",
        "coords",
        "bus_ids",
        "W_dist",
        "W_road",
        "W_corr",
        "W_mi",
        "W_gran",
        "W_layer5",
        "meta",
    }
    missing = sorted(required - set(cache))
    if missing:
        raise BoundaryError(f"SimBench cache is missing required fields: {missing}")
    metadata = cache["meta"]
    if not isinstance(metadata, Mapping):
        raise BoundaryError("cache meta is not a mapping")
    expected_metadata = {
        "system": "simbench",
        "scale_id": spec.scale_id,
        "simbench_code": spec.simbench_code,
        "signal": "voltage_vm_pu",
        "N": spec.bus_count,
        "T": spec.row_count,
        "sampling": "15min",
        "failed_powerflows": 0,
    }
    for key, expected in expected_metadata.items():
        if metadata.get(key) != expected:
            raise BoundaryError(f"cache metadata differs for {key}: expected {expected!r}")

    raw = np.asarray(cache["X_raw"])
    legacy_centered = np.asarray(cache["X"])
    shape = (spec.row_count, spec.bus_count)
    if raw.dtype != np.dtype(np.float64) or raw.shape != shape:
        raise BoundaryError("cache X_raw is not the fixed float64 voltage matrix")
    if legacy_centered.dtype != np.dtype(np.float64) or legacy_centered.shape != shape:
        raise BoundaryError("cache X does not match the fixed voltage matrix axis")
    if not np.all(np.isfinite(raw)) or np.any(raw <= 0.0):
        raise BoundaryError("cache X_raw is not finite positive per-unit voltage")
    if not np.all(np.isfinite(legacy_centered)):
        raise BoundaryError("cache legacy X contains a non-finite value")

    ids = _bus_ids(cache, spec)
    timestamps = _timestamps_us(cache["dates"], spec)
    topology = _physical_topology(cache, spec)

    train = np.ascontiguousarray(raw[: spec.train_rows])
    validation = np.ascontiguousarray(raw[spec.train_rows : spec.validation_stop])
    future = np.ascontiguousarray(raw[spec.validation_stop :])
    center = np.ascontiguousarray(train.mean(axis=0, dtype=np.float64))
    standard_deviation = np.ascontiguousarray(train.std(axis=0, ddof=0))
    scale = np.ascontiguousarray(np.maximum(standard_deviation, 1e-6))
    if not np.all(np.isfinite(center)) or not np.all(np.isfinite(scale)):
        raise BoundaryError("training-derived voltage location or scale is non-finite")
    if np.any(scale <= 0.0):
        raise BoundaryError("training-derived voltage scale is non-positive")

    def transform(values: np.ndarray) -> np.ndarray:
        result = (values - center[None, :]) / scale[None, :]
        if not np.all(np.isfinite(result)):
            raise BoundaryError("training-frozen voltage transform produced a non-finite value")
        return np.ascontiguousarray(result, dtype=np.float64)

    return PreparedBoundary(
        source_path=source_path,
        bus_ids=ids,
        timestamps_us=timestamps,
        physical_topology=topology,
        train_voltage_pu=train,
        validation_voltage_pu=validation,
        future_voltage_pu=future,
        train_model_input_z=transform(train),
        validation_model_input_z=transform(validation),
        future_model_input_z=transform(future),
        train_center_voltage_pu=center,
        train_scale_voltage_pu=scale,
    )


def load_boundary(cache_path: Path, *, spec: BoundarySpec = SIMBENCH_L0) -> PreparedBoundary:
    path = cache_path.resolve(strict=True)
    if path.name != SOURCE_RELATIVE_PATH.name:
        raise BoundaryError("source filename differs from the registered SimBench L0 cache")
    try:
        with path.open("rb") as handle:
            cache = pickle.load(handle)
    except (OSError, pickle.UnpicklingError, EOFError) as exc:
        raise BoundaryError("registered SimBench L0 cache cannot be loaded") from exc
    if not isinstance(cache, Mapping):
        raise BoundaryError("registered SimBench L0 cache does not contain a mapping")
    return prepare_boundary(cache, source_path=path, spec=spec)


def _split_record(prepared: PreparedBoundary, spec: BoundarySpec) -> dict[str, Any]:
    ticks = prepared.timestamps_us
    return {
        "policy": "fixed_chronological_60_10_30_round_v1",
        "sampling_seconds": spec.sampling_seconds,
        "training": {
            "half_open_rows": [0, spec.train_rows],
            "count": spec.train_rows,
            "first_timestamp_us": int(ticks[0]),
            "last_timestamp_us": int(ticks[spec.train_rows - 1]),
        },
        "validation": {
            "half_open_rows": [spec.train_rows, spec.validation_stop],
            "count": spec.validation_rows,
            "first_timestamp_us": int(ticks[spec.train_rows]),
            "last_timestamp_us": int(ticks[spec.validation_stop - 1]),
        },
        "future": {
            "half_open_rows": [spec.validation_stop, spec.row_count],
            "count": spec.future_rows,
            "first_timestamp_us": int(ticks[spec.validation_stop]),
            "last_timestamp_us": int(ticks[-1]),
        },
    }


def _preprocessing_record(prepared: PreparedBoundary) -> dict[str, Any]:
    return {
        "source_signal": "bus_voltage_magnitude_pu",
        "fit_partition": "training_only",
        "location": "per_bus_training_mean",
        "scale": "max(per_bus_training_population_std,1e-6)",
        "transform": "(voltage_pu-location)/scale",
        "missing_value_imputation": "none_all_source_values_finite",
        "center_semantic_sha256": _array_sha256(prepared.train_center_voltage_pu),
        "scale_semantic_sha256": _array_sha256(prepared.train_scale_voltage_pu),
    }


def build_manifests(
    prepared: PreparedBoundary,
    *,
    spec: BoundarySpec = SIMBENCH_L0,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Build identity-linked manifests without admitting held-out data upstream."""

    split = _split_record(prepared, spec)
    preprocessing = _preprocessing_record(prepared)
    training_arrays = {
        "bus_ids.npy": prepared.bus_ids,
        "train_center_voltage_pu.npy": prepared.train_center_voltage_pu,
        "train_model_input_z.npy": prepared.train_model_input_z,
        "train_scale_voltage_pu.npy": prepared.train_scale_voltage_pu,
        "train_timestamps_us.npy": prepared.timestamps_us[: spec.train_rows],
        "train_voltage_pu.npy": prepared.train_voltage_pu,
    }
    training = _manifest(
        {
            "schema": f"{CONTRACT}_training_graph_input",
            "scale_id": spec.scale_id,
            "source_cache_path": SOURCE_RELATIVE_PATH.as_posix(),
            "source_candidate_bus_count": spec.bus_count,
            "retained_bus_count": len(prepared.bus_ids),
            "bus_universe": (
                "fixed_1942_bus_universe_of_1-HVMV-mixed-all-0-sw; "
                "all_cached_X_raw_values_finite_and_no_powerflow_failed"
            ),
            "split": split,
            "preprocessing": preprocessing,
            "artifacts": {
                name: _array_record("training_graph_input", name, value)
                for name, value in sorted(training_arrays.items())
            },
            "physical_topology": _topology_record(prepared.physical_topology),
            "full_window_centered_X_used": False,
            "full_window_data_driven_graph_layers_used": [],
            "validation_observation_identity_included": False,
            "future_observation_identity_included": False,
            "permitted_use": "training_only_graph_fit_and_sensor_placement_structure",
        }
    )
    validation_arrays = {
        "validation_model_input_z.npy": prepared.validation_model_input_z,
        "validation_timestamps_us.npy": prepared.timestamps_us[
            spec.train_rows : spec.validation_stop
        ],
        "validation_voltage_pu.npy": prepared.validation_voltage_pu,
    }
    validation = _manifest(
        {
            "schema": f"{CONTRACT}_validation_visible",
            "scale_id": spec.scale_id,
            "training_graph_input_manifest_sha256": training["manifest_sha256"],
            "split": split,
            "preprocessing": preprocessing,
            "artifacts": {
                name: _array_record("validation_visible", name, value)
                for name, value in sorted(validation_arrays.items())
            },
            "future_observation_identity_included": False,
            "validation_selection_permitted": True,
            "future_evaluation_permitted": False,
        }
    )
    future_arrays = {
        "future_model_input_z.npy": prepared.future_model_input_z,
        "future_timestamps_us.npy": prepared.timestamps_us[spec.validation_stop :],
        "future_voltage_pu.npy": prepared.future_voltage_pu,
    }
    future = _manifest(
        {
            "schema": f"{CONTRACT}_sealed_future_preparatory",
            "scale_id": spec.scale_id,
            "training_graph_input_manifest_sha256": training["manifest_sha256"],
            "split": split,
            "preprocessing": preprocessing,
            "artifacts": {
                name: _array_record("sealed_future_preparatory", name, value)
                for name, value in sorted(future_arrays.items())
            },
            "preparatory_only": True,
            "future_evaluation_started": False,
        }
    )
    return training, validation, future


def _write_npy(path: Path, value: np.ndarray) -> None:
    with path.open("xb") as handle:
        np.save(handle, value, allow_pickle=False)
        handle.flush()
        os.fsync(handle.fileno())


def _write_sparse(path: Path, value: sp.csr_matrix) -> None:
    with path.open("xb") as handle:
        sp.save_npz(handle, value, compressed=True)
        handle.flush()
        os.fsync(handle.fileno())


def _write_json(path: Path, value: Mapping[str, Any]) -> None:
    with path.open("xb") as handle:
        handle.write(canonical_json_bytes(value))
        handle.flush()
        os.fsync(handle.fileno())


def publish_boundary(
    prepared: PreparedBoundary,
    *,
    output: Path,
    spec: BoundarySpec = SIMBENCH_L0,
) -> dict[str, Any]:
    """Publish the three fixed views; refuse every pre-existing output root."""

    root = output.absolute()
    if root.exists():
        raise BoundaryError(f"output already exists: {root}")
    if not root.parent.is_dir():
        raise BoundaryError("output parent must already exist")
    training_manifest, validation_manifest, future_manifest = build_manifests(prepared, spec=spec)
    try:
        root.mkdir()
        training_dir = root / "training_graph_input"
        validation_dir = root / "validation_visible"
        future_dir = root / "sealed_future_preparatory"
        training_dir.mkdir()
        validation_dir.mkdir()
        future_dir.mkdir()

        training_arrays = {
            "bus_ids.npy": prepared.bus_ids,
            "train_center_voltage_pu.npy": prepared.train_center_voltage_pu,
            "train_model_input_z.npy": prepared.train_model_input_z,
            "train_scale_voltage_pu.npy": prepared.train_scale_voltage_pu,
            "train_timestamps_us.npy": prepared.timestamps_us[: spec.train_rows],
            "train_voltage_pu.npy": prepared.train_voltage_pu,
        }
        for name, value in sorted(training_arrays.items()):
            _write_npy(training_dir / name, value)
        _write_sparse(training_dir / "physical_topology.npz", prepared.physical_topology)
        _write_json(training_dir / "manifest.json", training_manifest)

        validation_arrays = {
            "validation_model_input_z.npy": prepared.validation_model_input_z,
            "validation_timestamps_us.npy": prepared.timestamps_us[
                spec.train_rows : spec.validation_stop
            ],
            "validation_voltage_pu.npy": prepared.validation_voltage_pu,
        }
        for name, value in sorted(validation_arrays.items()):
            _write_npy(validation_dir / name, value)
        _write_json(validation_dir / "manifest.json", validation_manifest)

        future_arrays = {
            "future_model_input_z.npy": prepared.future_model_input_z,
            "future_timestamps_us.npy": prepared.timestamps_us[spec.validation_stop :],
            "future_voltage_pu.npy": prepared.future_voltage_pu,
        }
        for name, value in sorted(future_arrays.items()):
            _write_npy(future_dir / name, value)
        _write_json(future_dir / "manifest.json", future_manifest)

        complete = _manifest(
            {
                "schema": f"{CONTRACT}_complete",
                "scale_id": spec.scale_id,
                "training_graph_input_manifest_sha256": training_manifest["manifest_sha256"],
                "validation_visible_manifest_sha256": validation_manifest["manifest_sha256"],
                "sealed_future_preparatory_manifest_sha256": future_manifest["manifest_sha256"],
                "published_views": [
                    "training_graph_input",
                    "validation_visible",
                    "sealed_future_preparatory",
                ],
                "complete_manifest_published_last": True,
                "scientific_jobs_started": False,
                "future_evaluation_started": False,
            }
        )
        _write_json(root / "complete.json", complete)
    except BaseException as exc:
        if root.exists():
            raise PartialPublicationError(
                f"partial output preserved for inspection: {root}"
            ) from exc
        raise
    return complete


def _read_only_summary(
    prepared: PreparedBoundary, *, spec: BoundarySpec = SIMBENCH_L0
) -> dict[str, Any]:
    training, validation, future = build_manifests(prepared, spec=spec)
    return {
        "event": "stage2_simbench_power_l0_boundary_read_only_plan",
        "read_only": True,
        "write_performed": False,
        "source_cache": str(prepared.source_path),
        "scale_id": spec.scale_id,
        "source_candidate_bus_count": spec.bus_count,
        "retained_bus_count": len(prepared.bus_ids),
        "failed_powerflows": 0,
        "all_X_raw_finite": True,
        "split_counts": {
            "training": spec.train_rows,
            "validation": spec.validation_rows,
            "future": spec.future_rows,
        },
        "training_graph_input_manifest_sha256": training["manifest_sha256"],
        "validation_visible_manifest_sha256": validation["manifest_sha256"],
        "sealed_future_preparatory_manifest_sha256": future["manifest_sha256"],
        "full_window_centered_X_used": False,
        "full_window_data_driven_graph_layers_used": [],
        "scientific_jobs_started": False,
        "future_evaluation_started": False,
    }


def _verify_cwd() -> None:
    if Path.cwd().resolve() != REPO_ROOT.resolve():
        raise BoundaryError("cwd must be the repository root containing this adapter")


def _verify_cpu_node() -> None:
    host = socket.gethostname().split(".", 1)[0].lower()
    allowed = {f"node{index:03d}" for index in range(1, 7)}
    if host not in allowed:
        raise BoundaryError("publication is restricted to node001--node006")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--output", type=Path)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    try:
        args = parse_args(argv)
        _verify_cwd()
        if args.write and args.output is None:
            raise BoundaryError("--write requires an explicit --output directory")
        if not args.write and args.output is not None:
            raise BoundaryError("--output is only valid with --write")
        prepared = load_boundary(args.cache)
        if not args.write:
            result = _read_only_summary(prepared)
        else:
            _verify_cpu_node()
            result = publish_boundary(prepared, output=args.output)
            result = {
                "event": "stage2_simbench_power_l0_boundary_published",
                "output": str(args.output.absolute()),
                "write_performed": True,
                "complete_manifest_sha256": result["manifest_sha256"],
                "scientific_jobs_started": False,
                "future_evaluation_started": False,
            }
        sys.stdout.buffer.write(canonical_json_bytes(result) + b"\n")
        return 0
    except PartialPublicationError as exc:
        error = {
            "event": "stage2_simbench_power_l0_boundary_partial",
            "error": f"{type(exc).__name__}: {exc}",
            "write_performed": "UNKNOWN_OR_PARTIAL",
            "scientific_jobs_started": False,
        }
        sys.stderr.buffer.write(canonical_json_bytes(error) + b"\n")
        return 3
    except Exception as exc:
        error = {
            "event": "stage2_simbench_power_l0_boundary_blocked",
            "error": f"{type(exc).__name__}: {exc}",
            "write_performed": False,
            "scientific_jobs_started": False,
        }
        sys.stderr.buffer.write(canonical_json_bytes(error) + b"\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
