"""Compute-node binding of accepted EPA assets to the retained-input service.

No CLI, installation, dispatch or import-time file access. The two fixed 2022
cohorts reuse their saved training fits and ranking. Raw validation truth is
opened only after a coordinate's retained-input prediction has returned.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path, PurePosixPath
import socket

import numpy as np
import scipy.sparse as sp

from scripts.revision import stage1b_epa_88101_2022_fixed_transfer_availability_20261104_r1 as transfer
from scripts.revision import stage2_epa_88101_train_only_tikhonov_calibration_20261108_r1 as training
from scripts.revision import stage2_epa_88101_sample_lmmse_prefix_binding_20261105_r1 as saved
from scripts.revision import stage2_epa_88101_retained_prediction_service_20261108_r1 as service

NAME = "stage2_epa_88101_service_file_binding_20261109_r1"


def source_inputs(case):
    """Exact existing assets for a future scoped controller; no source is read."""
    n = training.CASES[case]["N"]
    validation, fitted = transfer.source_inputs(case), training.source_inputs(case)
    sources = {}
    for role in ("input_complete", "input_manifest", "graph_complete", "guidance_complete"):
        sources[role] = dict(validation[role], read_phase="metadata")
    for role in ("boundary_manifest", "boundary_complete", "accepted_ID_metadata", "accepted_fit_metadata"):
        sources[role] = dict(fitted[role], read_phase="metadata")
    for role in ("input_ids", "graph_ids", "ranking", "ranked_ids", "timestamps"):
        sources[role] = dict(validation[role], read_phase="axes")
    for role in ("validation_z", "raw_observed"):
        sources[role] = dict(validation[role], read_phase="retained_input")
    sources["full_basis"] = dict(validation["full_basis"], read_phase="training_assets")
    for role in ("center", "scale", "operator"):
        sources[role] = dict(fitted[role], read_phase="training_assets")
    sources["boundary_ids"] = dict(fitted["physical_ids"], read_phase="axes")
    locations = saved.saved_fit_locations(case)
    for role, filename, size in (("mean_z", "mean_z.npy", n * 8),
            ("covariance", "covariance.npy", n * n * 8),
            ("fit_ids", "physical_node_ids.npy", n * 44),
            ("row_indices", "row_indices.npy", n * 8)):
        sources[role] = dict(path=locations[filename], max_bytes=size + 65536, read_phase="training_assets")
    # materialize_case in the accepted 2022 producer saves the untouched raw
    # concentrations here, separately from the causal model-coordinate file.
    own = PurePosixPath(transfer.specification(case)["input"])
    sources["raw_truth"] = dict(path=(own / "validation_pm25.npy").as_posix(),
        max_bytes=8760 * n * 8 + 512, read_phase="downstream_scoring")
    return sources


def _compute_node():
    if (socket.gethostname().split(".", 1)[0] not in training.NODES
            or os.getuid() != 1004 or os.getgid() != 1008):
        raise RuntimeError("EPA scientific asset reads require the approved compute account/node")


def _path(sources, role):
    entry = sources[role]
    path = Path(entry["path"])
    if not 0 < path.stat().st_size <= entry["max_bytes"]:
        raise ValueError("accepted EPA asset is empty or exceeds its original bound: " + role)
    return path


def _json(sources, role):
    return json.loads(_path(sources, role).read_text(encoding="utf-8"))


def _array(sources, role, artifacts, filename, shape, dtype):
    value = np.load(_path(sources, role), mmap_mode="r", allow_pickle=False)
    expected = dict(shape=list(shape), dtype=str(np.dtype(dtype)))
    if value.shape != shape or value.dtype != np.dtype(dtype) or artifacts.get(filename) != expected:
        raise ValueError("accepted EPA artifact declaration/axis differs: " + role)
    return value


@dataclass(frozen=True)
class EPAFileInputs:
    case: str
    binding: service.EPAServiceBinding
    sources: dict
    raw_truth_record: dict
    physical_ids: np.ndarray
    timestamps_us: np.ndarray
    model_input_z: np.ndarray
    raw_mask: np.ndarray


def load_case(case):
    """Load saved fits and validation inputs, never raw truth or a training series."""
    _compute_node()
    sources = source_inputs(case)
    records = {role: _json(sources, role) for role in (
        "input_complete", "input_manifest", "graph_complete", "guidance_complete",
        "boundary_manifest", "boundary_complete", "accepted_ID_metadata", "accepted_fit_metadata")}
    own, _ = transfer.validate_records(case, *(records[role] for role in (
        "input_complete", "input_manifest", "graph_complete", "guidance_complete")))
    training.bind_metadata(case, *(records[role] for role in (
        "boundary_manifest", "boundary_complete", "graph_complete", "accepted_fit_metadata")))
    n, k = training.CASES[case]["N"], training.CASES[case]["K"]
    valid = own["artifacts"]
    boundary = records["boundary_manifest"]["artifacts"]
    graph = records["graph_complete"]["artifacts"]
    fit = records["accepted_fit_metadata"]["arrays"]
    arrays = {}
    for role, artifacts, filename, shape, dtype in (
        ("input_ids", valid, "node_ids.npy", (n,), "U11"),
        ("timestamps", valid, "validation_timestamps_us.npy", (8760,), "int64"),
        ("graph_ids", graph, "node_ids.npy", (n,), "U11"),
        ("boundary_ids", boundary, "node_ids.npy", (n,), "U11"),
        ("full_basis", graph, "node_basis.npy", (n, n), "float64"),
        ("center", boundary, "train_center_pm25.npy", (n,), "float64"),
        ("scale", boundary, "train_scale_pm25.npy", (n,), "float64"),
        ("mean_z", fit, "mean_z.npy", (n,), "float64"),
        ("covariance", fit, "covariance.npy", (n, n), "float64"),
        ("fit_ids", fit, "physical_node_ids.npy", (n,), "U11"),
        ("row_indices", fit, "row_indices.npy", (n,), "int64"),
        ("validation_z", valid, "validation_model_coordinate_z.npy", (8760, n), "float64"),
        ("raw_observed", valid, "validation_observed.npy", (8760, n), "bool")):
        arrays[role] = _array(sources, role, artifacts, filename, shape, dtype)
    # Guidance's accepted publication describes these arrays through its ranking
    # summary, rather than the graph/input artifacts dictionaries.
    for role in ("ranking", "ranked_ids"):
        arrays[role] = np.load(_path(sources, role), mmap_mode="r", allow_pickle=False)
    transfer.validate_axes(case, *(arrays[role] for role in (
        "input_ids", "graph_ids", "ranking", "ranked_ids", "timestamps")), np=np)
    if (not np.array_equal(arrays["input_ids"], arrays["boundary_ids"])
            or not np.array_equal(arrays["input_ids"], arrays["fit_ids"])
            or int(arrays["raw_observed"].sum()) != transfer.CASES[case]["observed_count"]):
        raise ValueError("accepted fit/training/validation physical axis or raw-mask count differs")
    operator = sp.load_npz(_path(sources, "operator"))
    declaration = dict(format="scipy_csr_npz", shape=[n, n], dtype="float64", nnz=operator.nnz)
    if graph.get("normalized_node_operator.npz") != declaration:
        raise ValueError("accepted normalized operator declaration differs")
    binding = service.bind_training_assets(case,
        id_record=records["accepted_ID_metadata"], fit_complete=records["accepted_fit_metadata"],
        mean_z=arrays["mean_z"], covariance=arrays["covariance"], physical_ids=arrays["fit_ids"],
        row_indices=arrays["row_indices"], graph_physical_ids=arrays["graph_ids"],
        center_pm25=arrays["center"], scale_pm25=arrays["scale"], laplacian=operator,
        low_frequency_basis=arrays["full_basis"][:, :k])
    if not np.array_equal(binding.complete_ranking, arrays["ranking"]):
        raise ValueError("fixed station-ID record and original guidance ranking differ")
    return EPAFileInputs(case, binding, sources, valid, arrays["input_ids"],
        arrays["timestamps"], arrays["validation_z"], arrays["raw_observed"])


def evaluate_coordinate(loaded, *, method, sensor_budget):
    """Predict one original coordinate, then return only its downstream scores."""
    _compute_node()
    retained = service.retain_inputs(loaded.binding, sensor_budget=sensor_budget,
        model_input_z=loaded.model_input_z, raw_mask=loaded.raw_mask,
        physical_ids=loaded.physical_ids, timestamps_us=loaded.timestamps_us)
    prediction = service.predict_retained(loaded.binding, retained, method=method)
    truth = _array(loaded.sources, "raw_truth", loaded.raw_truth_record,
        "validation_pm25.npy", (8760, len(loaded.physical_ids)), "float64")
    return service.score_complete_validation(loaded.binding, prediction,
        raw_truth_pm25=truth, raw_mask=loaded.raw_mask, physical_ids=loaded.physical_ids,
        timestamps_us=loaded.timestamps_us)
