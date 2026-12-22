from __future__ import annotations

import json
import os
import pickle
from pathlib import Path

import numpy as np
import scipy.sparse as sp
from threadpoolctl import threadpool_limits

from scripts.revision import stage2_train_only_multilayer_cpu_parallel as parallel
from scripts.revision import stage2_train_only_multilayer_v2 as builder


def _synthetic_boundary(rows: int) -> builder.TrainingBoundary:
    detector_ids = np.asarray([101, 103, 107, 109, 113, 127], dtype=np.int64)
    time = np.arange(rows, dtype=np.float64)
    daily = np.sin(2.0 * np.pi * time / 24.0)
    slower = np.cos(2.0 * np.pi * time / 37.0)
    target = np.column_stack(
        (
            120.0 + 12.0 * daily + 3.0 * slower,
            100.0 + 9.0 * np.roll(daily, 1) + 2.0 * slower,
            85.0 + 7.0 * np.roll(daily, 2) - slower,
            70.0 + 5.0 * np.sin(2.0 * np.pi * time / 16.0),
            60.0 + 4.0 * np.roll(slower, 1) + daily,
            50.0 + 3.0 * np.roll(daily, 3) + 0.5 * slower,
        )
    ).astype(np.float64)
    arrays = {
        "detector_ids.npy": detector_ids,
        "detector_freeway.npy": np.full(6, 80, dtype=np.int64),
        "detector_direction.npy": np.asarray(["N"] * 6),
        "detector_absolute_postmile.npy": np.arange(6, dtype=np.float64),
        "detector_latitude.npy": 37.0 + 0.01 * np.arange(6, dtype=np.float64),
        "detector_longitude.npy": -122.0 + 0.005 * np.arange(6, dtype=np.float64),
        "train_target_flow.npy": target,
        "train_observation_mask.npy": np.ones(target.shape, dtype=np.bool_),
        "train_timestamps_us.npy": (
            np.datetime64("2026-04-13T00:00:00", "us").astype(np.int64)
            + np.arange(rows, dtype=np.int64) * 300 * 1_000_000
        ),
    }
    return builder.TrainingBoundary(
        directory=Path("synthetic-training-graph-input"),
        manifest={},
        manifest_file_sha256="a" * 64,
        manifest_payload_sha256="b" * 64,
        arrays=arrays,
    )


def _assert_same_csr(left: sp.csr_matrix, right: sp.csr_matrix) -> None:
    assert left.shape == right.shape
    assert np.array_equal(left.indptr, right.indptr)
    assert np.array_equal(left.indices, right.indices)
    assert np.array_equal(left.data, right.data)


def test_parallel_artifact_is_identical_to_serial_reference(monkeypatch) -> None:
    rows = 96
    monkeypatch.setattr(builder, "TRAINING_ROWS", rows)
    monkeypatch.setattr(builder, "WEEK_ROWS", rows // 2)
    monkeypatch.setattr(builder, "validate_boundary_semantics", lambda _boundary: None)
    boundary = _synthetic_boundary(rows)
    graph_policy = builder.GraphPolicy(
        layer_k=2,
        pearson_screen_k=1,
        mi_neighbors=3,
        granger_lag=1,
        granger_alpha=0.05,
        layer5_min_samples=8,
    )
    physical_policy = builder.PhysicalPolicy(
        road_half_window=1,
        road_sigma_pm=1.0,
        spatial_k=1,
        spatial_sigma_km=2.0,
    )

    with threadpool_limits(limits=1):
        serial = builder.build_graph_artifact(
            boundary,
            mode="mechanism_w1_to_w2",
            graph_policy=graph_policy,
            physical_policy=physical_policy,
        )
        process_parallel = parallel.build_graph_artifact_parallel(
            boundary,
            mode="mechanism_w1_to_w2",
            graph_policy=graph_policy,
            physical_policy=physical_policy,
            max_workers=2,
        )

    array_names = (
        "detector_ids",
        "X_raw",
        "X",
        "dates",
        "graph_fit_indices",
        "train_indices",
    )
    sparse_names = (
        "W_road",
        "W_dist",
        "W_corr",
        "W_corr_all_boundary_ties",
        "W_mi",
        "W_gran",
    )
    for name in array_names:
        assert np.array_equal(process_parallel[name], serial[name])
    for name in sparse_names:
        _assert_same_csr(process_parallel[name], serial[name])
    assert len(process_parallel["W_layer5"]) == len(serial["W_layer5"])
    for observed, expected in zip(process_parallel["W_layer5"], serial["W_layer5"], strict=True):
        _assert_same_csr(observed, expected)
    assert process_parallel["meta"] == serial["meta"]
    assert parallel.builder.artifact_filename(process_parallel) == builder.artifact_filename(serial)
    assert pickle.dumps(process_parallel, protocol=pickle.HIGHEST_PROTOCOL) == pickle.dumps(
        serial, protocol=pickle.HIGHEST_PROTOCOL
    )


def test_parallel_runner_uses_single_thread_numerical_processes() -> None:
    assert os.environ["OMP_NUM_THREADS"] == "1"
    assert os.environ["MKL_NUM_THREADS"] == "1"
    assert os.environ["OPENBLAS_NUM_THREADS"] == "1"
    assert parallel.DEFAULT_PROCESS_COUNT == 12


def test_write_is_rejected_outside_cpu_nodes(monkeypatch, capsys) -> None:
    monkeypatch.setattr(parallel.socket, "gethostname", lambda: "node007")
    monkeypatch.setattr(
        builder,
        "load_training_boundary",
        lambda _path: (_ for _ in ()).throw(AssertionError("input must not be loaded")),
    )
    result = parallel.run(
        [
            "--training-graph-input",
            "unused",
            "--write",
            "--expected-self-sha256",
            "0" * 64,
            "--expected-input-manifest-sha256",
            "1" * 64,
        ]
    )
    assert result == 2
    event = json.loads(capsys.readouterr().out)
    assert event == {
        "error_type": "ContractError",
        "event": "stage2_train_only_multilayer_v2_blocked",
    }
