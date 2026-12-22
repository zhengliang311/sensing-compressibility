from __future__ import annotations

import copy
import hashlib
import io
import json
import os
import pickle
import shutil
import stat
import uuid
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import scipy.sparse as sp

from scripts.revision import stage2_actionable_node_bandwidth as actionable
from scripts.revision import stage2_train_only_multilayer_v2 as builder

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def tmp_path() -> Path:
    root = ROOT / "output" / f"pytest_stage2_multilayer_v2_{uuid.uuid4().hex}"
    root.mkdir(parents=True)
    try:
        yield root
    finally:

        def make_writable_then_retry(function, path, _error):
            os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
            function(path)

        shutil.rmtree(root, onerror=make_writable_then_retry)


def _npy_bytes(value: np.ndarray) -> bytes:
    stream = io.BytesIO()
    np.save(stream, np.ascontiguousarray(value), allow_pickle=False)
    return stream.getvalue()


def _source_records() -> list[dict[str, object]]:
    records: list[dict[str, object]] = [
        {
            "path": "data/pems/d04_text_meta_2026_04_08.txt",
            "bytes": 17,
            "sha256": hashlib.sha256(b"metadata").hexdigest(),
            "role": "metadata",
            "date": None,
        }
    ]
    for day in range(13, 27):
        date = f"2026-04-{day:02d}"
        path = f"data/pems/d04_text_station_5min_2026_04_{day:02d}.txt.gz"
        records.append(
            {
                "path": path,
                "bytes": 100 + day,
                "sha256": hashlib.sha256(path.encode()).hexdigest(),
                "role": "training",
                "date": date,
            }
        )
    return sorted(records, key=lambda item: str(item["path"]))


def _arrays(*, week2_shift: float = 0.0) -> dict[str, np.ndarray]:
    rows = builder.TRAINING_ROWS
    ids = np.asarray([101, 103, 107, 109], dtype=np.int64)
    time = np.arange(rows, dtype=np.float64)
    daily = np.sin(2.0 * np.pi * time / 288.0)
    weekly = np.cos(2.0 * np.pi * time / builder.WEEK_ROWS)
    target = np.column_stack(
        (
            120.0 + 18.0 * daily + 4.0 * weekly,
            90.0 + 12.0 * np.roll(daily, 1) + 2.0 * weekly,
            70.0 + 8.0 * np.cos(2.0 * np.pi * time / 144.0) - weekly,
            50.0 + 5.0 * np.sin(2.0 * np.pi * time / 96.0) + 0.5 * daily,
        )
    ).astype(np.float64)
    if week2_shift:
        phase = np.arange(builder.WEEK_ROWS, dtype=np.float64)
        target[builder.WEEK_ROWS :, 0] += week2_shift * (1.1 + np.sin(2.0 * np.pi * phase / 73.0))
        target[builder.WEEK_ROWS :, 1] += week2_shift * (1.2 + np.cos(2.0 * np.pi * phase / 61.0))
    mask = np.ones(target.shape, dtype=np.bool_)
    percent = np.full(target.shape, 100.0, dtype=np.float64)
    log_signal = np.log1p(target)
    impute = np.median(log_signal, axis=0)
    center = np.mean(log_signal, axis=0)
    deviation = np.std(log_signal, axis=0, ddof=0)
    scale = np.where(deviation > 1.0e-12, deviation, 1.0)
    timestamps = (
        np.datetime64("2026-04-13T00:00:00", "us").astype(np.int64)
        + np.arange(rows, dtype=np.int64) * builder.SAMPLING_SECONDS * 1_000_000
    )
    counts = np.full(ids.shape, rows, dtype=np.int64)
    return {
        "candidate_detector_ids.npy": ids.copy(),
        "candidate_eligible_mask.npy": np.ones(ids.shape, dtype=np.bool_),
        "candidate_training_observed_counts.npy": counts.copy(),
        "detector_absolute_postmile.npy": np.asarray([0.0, 1.0, 1.0, 2.0]),
        "detector_direction.npy": np.asarray(["N", "N", "N", "N"]),
        "detector_district.npy": np.full(ids.shape, 4, dtype=np.int64),
        "detector_freeway.npy": np.full(ids.shape, 80, dtype=np.int64),
        "detector_ids.npy": ids,
        "detector_lanes.npy": np.asarray([3.0, 4.0, 3.0, 2.0]),
        "detector_latitude.npy": np.asarray([37.0, 37.01, 37.01, 37.02]),
        "detector_longitude.npy": np.asarray([-122.0, -122.0, -121.99, -122.0]),
        "eligibility_observed_counts.npy": counts.copy(),
        "eligibility_rank_detector_ids.npy": ids.copy(),
        "train_center_log1p.npy": center,
        "train_impute_log1p.npy": impute,
        "train_model_input_z.npy": (log_signal - center[None, :]) / scale[None, :],
        "train_observation_mask.npy": mask,
        "train_percent_observed.npy": percent,
        "train_scale_log1p.npy": scale,
        "train_target_flow.npy": target,
        "train_timestamps_us.npy": timestamps,
    }


def _write_boundary(root: Path, *, week2_shift: float = 0.0) -> Path:
    directory = root / "training_graph_input"
    directory.mkdir(parents=True)
    arrays = _arrays(week2_shift=week2_shift)
    artifact_records: dict[str, dict[str, object]] = {}
    for name in builder.TRAINING_ARRAY_NAMES:
        payload = _npy_bytes(arrays[name])
        (directory / name).write_bytes(payload)
        artifact_records[name] = {
            "path": f"training_graph_input/{name}",
            "bytes": len(payload),
            "file_sha256": hashlib.sha256(payload).hexdigest(),
            "semantic_sha256": builder.raw_semantic_array_sha256(arrays[name], name=name),
        }

    minimum = int(np.ceil(builder.MINIMUM_TRAINING_COMPLETENESS * builder.TRAINING_ROWS))
    manifest: dict[str, object] = {
        "schema": builder.RAW_MANIFEST_SCHEMA,
        "scale_id": builder.SCALE_ID,
        "full_materializer_identity_included": False,
        "source_files": _source_records(),
        "source_observation_identity_counts": {
            "training": 14,
            "validation": 0,
            "future": 0,
        },
        "validation_observation_identity_included": False,
        "future_observation_identity_included": False,
        "detector_contract": {
            "count": 4,
            "candidate_count": 4,
            "ordering": "ascending_numeric_detector_id",
            "detector_ids_semantic_sha256": builder._domain_array_sha256(
                arrays["detector_ids.npy"],
                domain="stage2_pems_l1_training_selected_detector_ids_v1",
            ),
            "eligibility_source_partition": "training_weeks_1_2_only",
            "eligibility_min_fully_observed_fraction": 0.70,
            "eligibility_min_fully_observed_count": minimum,
            "fully_observed_definition": (
                "finite_nonnegative_total_flow AND samples>0 AND percent_observed==100"
            ),
            "fully_observed_policy_scope": (
                "conservative_target_validity_rule; partial-coverage rows retain quality "
                "metadata but are not ground-truth targets"
            ),
            "availability_selection_bias_must_be_reported": True,
            "eligibility_tie_break": "descending_training_observed_count_then_detector_id",
            "validation_or_future_eligibility_input": False,
            "candidate_detector_ids_semantic_sha256": builder._domain_array_sha256(
                arrays["candidate_detector_ids.npy"],
                domain="stage2_pems_l1_training_candidate_detector_ids_v1",
            ),
            "candidate_training_observed_counts_semantic_sha256": (
                builder._domain_array_sha256(
                    arrays["candidate_training_observed_counts.npy"],
                    domain="stage2_pems_l1_candidate_training_observed_counts_v1",
                )
            ),
            "candidate_eligible_mask_semantic_sha256": builder._domain_array_sha256(
                arrays["candidate_eligible_mask.npy"],
                domain="stage2_pems_l1_candidate_eligible_mask_v1",
            ),
        },
        "preprocessing_contract": {
            "modeling_transform": "log1p(total_flow)",
            "missing_input_method": "per_detector_training_only_observed_median_log1p",
            "normalization_center": "per_detector_training_only_observed_mean_log1p",
            "normalization_scale": (
                "per_detector_training_only_observed_population_std_or_one_if_le_1e-12"
            ),
            "validation_preprocessing_fit": False,
            "future_preprocessing_fit": False,
            "cross_boundary_backfill": False,
            "train_impute_semantic_sha256": builder._domain_array_sha256(
                arrays["train_impute_log1p.npy"],
                domain="stage2_pems_l1_train_impute_log1p_v1",
            ),
            "train_center_semantic_sha256": builder._domain_array_sha256(
                arrays["train_center_log1p.npy"],
                domain="stage2_pems_l1_train_center_log1p_v1",
            ),
            "train_scale_semantic_sha256": builder._domain_array_sha256(
                arrays["train_scale_log1p.npy"],
                domain="stage2_pems_l1_train_scale_log1p_v1",
            ),
        },
        "split_commitment": {
            "policy": builder.SPLIT_POLICY,
            "policy_sha256": builder.canonical_sha256(builder.SPLIT_POLICY),
            "train_timestamp_semantic_sha256": builder._domain_array_sha256(
                arrays["train_timestamps_us.npy"],
                domain="stage2_pems_l1_train_timestamps_us_v1",
            ),
            "validation_index_commitment": {
                "row_count": builder.WEEK_ROWS,
                "start": "2026-04-27",
                "end": "2026-05-03",
            },
            "future_index_commitment": {
                "row_count": builder.WEEK_ROWS,
                "start": "2026-05-04",
                "end": "2026-05-10",
            },
        },
        "artifacts": artifact_records,
        "permitted_use": "training_graph_fit_and_training_only_spectral_structure",
        "scientific_jobs_started": False,
    }
    manifest["manifest_payload_sha256"] = builder.canonical_sha256(manifest)
    (directory / "manifest.json").write_bytes(builder.canonical_json_bytes(manifest))
    return directory


def _quick_dependence(monkeypatch: pytest.MonkeyPatch) -> None:
    def quick_mi(
        signal: np.ndarray,
        detector_ids: np.ndarray,
        candidates: object,
        *,
        neighbors: int,
        k: int,
        random_state: int = 0,
        shard_count: int = 1,
    ) -> sp.csr_matrix:
        del candidates, neighbors, random_state, shard_count
        scores = builder.pearson_scores(signal) ** 2
        return builder.topk_adjacency_by_detector_id(scores, detector_ids, k=k)[0]

    def quick_granger(
        signal: np.ndarray,
        detector_ids: np.ndarray,
        candidates: object,
        *,
        lag: int,
        alpha: float,
        k: int | None = None,
        shard_count: int = 1,
    ) -> tuple[sp.csr_matrix, dict[str, object]]:
        del signal, candidates, k, shard_count
        graph = sp.csr_matrix((len(detector_ids), len(detector_ids)), dtype=np.float64)
        return graph, {
            "multiple_testing": "benjamini_hochberg_global_over_tested_directed_candidates",
            "alpha_hex": float(alpha).hex(),
            "hypothesis_count": 0,
            "rejected_directed_count": 0,
            "symmetrization": "maximum_of_opposite_directions",
            "adjacency_sha256": builder.sparse_matrix_sha256(graph),
            "test_lag": lag,
        }

    monkeypatch.setattr(builder, "mutual_information_graph", quick_mi)
    monkeypatch.setattr(builder, "granger_graph", quick_granger)


def test_loader_accepts_exact_21_file_training_closure(tmp_path: Path) -> None:
    boundary = builder.load_training_boundary(_write_boundary(tmp_path))
    assert set(boundary.arrays) == set(builder.TRAINING_ARRAY_NAMES)
    assert len(boundary.arrays) == 21
    assert boundary.manifest["source_observation_identity_counts"] == {
        "training": 14,
        "validation": 0,
        "future": 0,
    }


def test_loader_rejects_extra_file_without_reading_it(tmp_path: Path) -> None:
    directory = _write_boundary(tmp_path)
    forbidden = directory / "validation_target_flow.npy"
    forbidden.write_bytes(b"must-not-be-read")
    with pytest.raises(builder.ContractError, match="closure differs"):
        builder.load_training_boundary(directory)


def test_loader_rejects_byte_tampering(tmp_path: Path) -> None:
    directory = _write_boundary(tmp_path)
    target = directory / "detector_ids.npy"
    payload = bytearray(target.read_bytes())
    payload[-1] ^= 1
    target.write_bytes(payload)
    with pytest.raises(builder.ContractError, match="bytes differ"):
        builder.load_training_boundary(directory)


def test_loader_never_follows_manifest_source_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = _write_boundary(tmp_path)
    seen: list[tuple[tuple[int, int], Path, str]] = []
    original = builder._DirectoryAnchor.read_regular

    def recording_read(anchor: builder._DirectoryAnchor, name: str) -> bytes:
        seen.append((anchor.identity, anchor.path, name))
        return original(anchor, name)

    monkeypatch.setattr(builder._DirectoryAnchor, "read_regular", recording_read)
    builder.load_training_boundary(directory)
    assert len(seen) == 22
    assert {name for _identity, _path, name in seen} == {
        "manifest.json",
        *builder.TRAINING_ARRAY_NAMES,
    }
    assert len({identity for identity, _path, _name in seen}) == 1
    assert all(path == directory for _identity, path, _name in seen)


def test_input_anchor_blocks_or_detects_directory_rename_swap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = _write_boundary(tmp_path)
    moved = tmp_path / "training_graph_input_moved"
    original = builder._DirectoryAnchor.read_regular
    attacked = False
    rename_denied = False
    replacement_created = False

    def attack_once(anchor: builder._DirectoryAnchor, name: str) -> bytes:
        nonlocal attacked, rename_denied, replacement_created
        if not attacked:
            attacked = True
            try:
                os.rename(directory, moved)
                directory.mkdir()
                replacement_created = True
            except OSError:
                rename_denied = True
        return original(anchor, name)

    monkeypatch.setattr(builder._DirectoryAnchor, "read_regular", attack_once)
    try:
        if os.name == "nt":
            boundary = builder.load_training_boundary(directory)
            assert boundary.manifest_file_sha256
            assert rename_denied
        else:
            with pytest.raises(builder.ContractError, match="directory path identity changed"):
                builder.load_training_boundary(directory)
            assert replacement_created
    finally:
        if replacement_created:
            directory.rmdir()
            os.rename(moved, directory)
    assert attacked


def test_input_anchor_blocks_or_detects_parent_rename_swap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    container = tmp_path / "container"
    directory = _write_boundary(container)
    moved = tmp_path / "container_moved"
    original = builder._DirectoryAnchor.read_regular
    attacked = False
    rename_denied = False
    replacement_created = False

    def attack_once(anchor: builder._DirectoryAnchor, name: str) -> bytes:
        nonlocal attacked, rename_denied, replacement_created
        if not attacked:
            attacked = True
            try:
                os.rename(container, moved)
                container.mkdir()
                replacement_created = True
            except OSError:
                rename_denied = True
        return original(anchor, name)

    monkeypatch.setattr(builder._DirectoryAnchor, "read_regular", attack_once)
    detected = False
    try:
        try:
            builder.load_training_boundary(directory)
        except builder.ContractError:
            detected = True
    finally:
        if replacement_created:
            container.rmdir()
            os.rename(moved, container)
    assert attacked
    assert rename_denied or detected


def test_input_anchor_rejects_symlinked_parent(tmp_path: Path) -> None:
    real_parent = tmp_path / "real_parent"
    _write_boundary(real_parent)
    parent_link = tmp_path / "parent_link"
    try:
        parent_link.symlink_to(real_parent, target_is_directory=True)
    except (NotImplementedError, OSError) as exc:
        pytest.skip(f"directory symlinks unavailable: {exc}")
    with pytest.raises(builder.ContractError, match="canonical and non-symlinked"):
        builder.load_training_boundary(parent_link / "training_graph_input")


@pytest.mark.skipif(os.name != "nt", reason="Windows sharing semantics")
def test_windows_input_file_handle_denies_write_and_delete(tmp_path: Path) -> None:
    directory = _write_boundary(tmp_path)
    target = directory / "manifest.json"
    handle = builder._windows_open_locked_handle(target, directory=False)
    try:
        with pytest.raises(OSError):
            os.open(target, os.O_WRONLY)
        with pytest.raises(OSError):
            target.unlink()
    finally:
        builder._windows_close_handle(handle)
    assert target.is_file()


def test_default_cli_is_verified_plan_with_no_graph_compute(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    directory = _write_boundary(tmp_path)

    def forbidden_compute(*args: object, **kwargs: object) -> object:
        raise AssertionError("default plan must not compute graphs")

    monkeypatch.setattr(builder, "build_graph_artifact", forbidden_compute)
    assert builder.run(["--training-graph-input", str(directory)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["write_performed"] is False
    assert result["scientific_computation_performed"] is False
    assert result["file_count"] == 22


def test_write_requires_expected_self_sha(tmp_path: Path) -> None:
    directory = _write_boundary(tmp_path)
    assert (
        builder.run(
            [
                "--training-graph-input",
                str(directory),
                "--output-directory",
                str(tmp_path / "out"),
                "--write",
            ]
        )
        == 2
    )
    assert not (tmp_path / "out").exists()


def test_write_binds_reviewed_input_manifest_before_compute(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = _write_boundary(tmp_path)
    reviewed_self = "a" * 64
    monkeypatch.setattr(builder, "_self_sha256", lambda: reviewed_self)

    def forbidden_compute(*args: object, **kwargs: object) -> object:
        raise AssertionError("manifest mismatch must block before graph computation")

    monkeypatch.setattr(builder, "build_graph_artifact", forbidden_compute)
    assert (
        builder.run(
            [
                "--training-graph-input",
                str(directory),
                "--output-directory",
                str(tmp_path / "out"),
                "--expected-self-sha256",
                reviewed_self,
                "--expected-input-manifest-sha256",
                "0" * 64,
                "--write",
            ]
        )
        == 2
    )
    assert not (tmp_path / "out").exists()


def test_physical_and_pearson_ties_are_detector_id_deterministic() -> None:
    ids = np.asarray([10, 20, 30, 40], dtype=np.int64)
    freeway = np.asarray([80, 80, 80, 80], dtype=np.int64)
    direction = np.asarray(["N", "N", "N", "N"])
    postmile = np.asarray([0.0, 1.0, 1.0, 2.0])
    latitude = np.asarray([37.0, 37.01, 37.01, 37.02])
    longitude = np.asarray([-122.0, -122.0, -121.99, -122.0])
    road, spatial = builder.build_physical_layers(
        ids, freeway, direction, postmile, latitude, longitude
    )
    permutation = np.asarray([2, 0, 3, 1])
    road_permuted, spatial_permuted = builder.build_physical_layers(
        ids[permutation],
        freeway[permutation],
        direction[permutation],
        postmile[permutation],
        latitude[permutation],
        longitude[permutation],
    )
    inverse = np.argsort(permutation)
    assert np.allclose(road.toarray(), road_permuted[inverse][:, inverse].toarray())
    assert np.allclose(spatial.toarray(), spatial_permuted[inverse][:, inverse].toarray())

    scores = np.ones((4, 4), dtype=np.float64) - np.eye(4)
    primary, primary_audit = builder.topk_adjacency_by_detector_id(scores, ids, k=1)
    all_ties, all_ties_audit = builder.topk_adjacency_by_detector_id(
        scores, ids, k=1, include_all_boundary_ties=True
    )
    assert primary_audit["boundary_tie_node_count"] == 4
    assert all_ties_audit["extra_directed_edge_count"] == 8
    assert all_ties.nnz > primary.nnz


def test_benjamini_hochberg_is_global_step_up() -> None:
    rejected = builder.benjamini_hochberg(np.asarray([0.001, 0.01, 0.03, 0.2]), 0.05)
    assert rejected.tolist() == [True, True, True, False]


def test_target_shards_are_exact_and_upstream_bound() -> None:
    ids = np.asarray([3, 5, 8, 13, 21], dtype=np.int64)
    upstream = hashlib.sha256(b"candidate-and-signal").hexdigest()
    shards = builder.make_target_shards(
        ids, layer="mutual_information", shard_count=3, upstream_identity_sha256=upstream
    )
    assert [index for shard in shards for index in shard.target_indices] == list(range(5))
    assert len({shard.identity_sha256 for shard in shards}) == 3
    changed = builder.make_target_shards(
        ids,
        layer="mutual_information",
        shard_count=3,
        upstream_identity_sha256=hashlib.sha256(b"changed").hexdigest(),
    )
    assert [item.identity_sha256 for item in changed] != [item.identity_sha256 for item in shards]


def test_row_shard_merge_is_exact_and_rejects_lineage_forgery() -> None:
    ids = np.asarray([3, 5, 8, 13], dtype=np.int64)
    upstream = hashlib.sha256(b"closed-worker-upstream").hexdigest()
    plans = builder.make_target_shards(
        ids,
        layer="mutual_information",
        shard_count=2,
        upstream_identity_sha256=upstream,
    )
    candidates = tuple(
        np.asarray([index for index in range(4) if index != target], dtype=np.int64)
        for target in range(4)
    )
    results = []
    for plan in plans:
        rows = []
        for target_id in plan.target_detector_ids:
            rows.append(
                tuple(
                    (int(candidate_id), 1.0 / (1.0 + abs(int(candidate_id) - target_id)))
                    for candidate_id in ids
                    if int(candidate_id) != target_id
                )
            )
        results.append(
            builder.make_dependence_row_shard(
                plan,
                upstream_identity_sha256=upstream,
                rows=rows,
            )
        )
    graph, audit = builder.merge_dependence_row_shards(
        ids,
        candidates,
        results,
        layer="mutual_information",
        upstream_identity_sha256=upstream,
        k=2,
    )
    assert graph.shape == (4, 4)
    assert audit["shard_count"] == 2
    forged = [replace(results[0], identity_sha256="0" * 64), results[1]]
    with pytest.raises(builder.ContractError, match="result identity differs"):
        builder.merge_dependence_row_shards(
            ids,
            candidates,
            forged,
            layer="mutual_information",
            upstream_identity_sha256=upstream,
            k=2,
        )


def test_mi_is_fixed_random_and_granger_uses_global_bh() -> None:
    rng = np.random.default_rng(8)
    observations = 180
    cause = rng.normal(size=observations)
    effect = np.zeros(observations)
    for index in range(2, observations):
        effect[index] = 0.8 * cause[index - 1] + 0.1 * effect[index - 1]
    noise = rng.normal(size=observations)
    signal = np.column_stack((cause, effect, noise))
    ids = np.asarray([10, 20, 30], dtype=np.int64)
    candidates = tuple(
        np.asarray([other for other in range(3) if other != index], dtype=np.int64)
        for index in range(3)
    )
    first = builder.mutual_information_graph(
        signal, ids, candidates, neighbors=3, k=2, random_state=0
    )
    second = builder.mutual_information_graph(
        signal, ids, candidates, neighbors=3, k=2, random_state=0
    )
    assert builder.sparse_matrix_sha256(first) == builder.sparse_matrix_sha256(second)
    granger, audit = builder.granger_graph(signal, ids, candidates, lag=2, alpha=0.05)
    assert audit["multiple_testing"].startswith("benjamini_hochberg_global")
    assert audit["hypothesis_count"] == 6
    assert granger.shape == (3, 3)


def test_complete_real_math_artifact_validates(tmp_path: Path) -> None:
    boundary = builder.load_training_boundary(_write_boundary(tmp_path))
    artifact = builder.build_graph_artifact(
        boundary,
        mode="mechanism_w1_to_w2",
        graph_policy=builder.GraphPolicy(
            layer_k=2,
            pearson_screen_k=2,
            mi_neighbors=3,
            granger_lag=2,
            granger_alpha=0.05,
            layer5_period="week",
            layer5_min_samples=96,
        ),
    )
    builder.validate_graph_artifact(artifact)
    assert artifact["meta"]["granger_audit"]["merge_identity_sha256"]
    assert len(
        artifact["meta"]["dependence_execution"]["mutual_information"]["target_shards"]
    ) == 4


def test_dual_artifacts_roll_forward_and_integrate_with_actionable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _quick_dependence(monkeypatch)
    boundary = builder.load_training_boundary(_write_boundary(tmp_path / "base"))
    deployment = builder.build_graph_artifact(boundary, mode="deployment_all_train")
    mechanism = builder.build_graph_artifact(boundary, mode="mechanism_w1_to_w2")
    assert deployment["X"].shape == (builder.TRAINING_ROWS, 4)
    assert mechanism["X"].shape == (builder.WEEK_ROWS, 4)
    assert mechanism["graph_fit_indices"].tolist() == list(range(builder.WEEK_ROWS))
    assert mechanism["train_indices"][0] == builder.WEEK_ROWS
    assert mechanism["meta"]["roll_forward"]["week2_target_values_enter_graph_fit"] is False
    assert (
        mechanism["meta"]["roll_forward"]["week2_availability_can_change_detector_universe"] is True
    )
    assert mechanism["meta"]["roll_forward"]["l5_temporal_persistence_non_degenerate"] is False
    result = actionable.analyze_actionable_node_bandwidth(
        mechanism,
        mechanism["X_raw"],
        mechanism["train_indices"],
        epsilon=0.20,
        layer_keys=("W_road", "W_corr", "W_mi", "W_gran"),
        solver="dense",
    )
    assert result.node_count == 4
    assert result.training_observation_count == builder.WEEK_ROWS
    assert result.component_names == ("W_road", "W_corr", "W_mi", "W_gran")
    assert result.identity()["K_op_definition"] == actionable.K_OP_DEFINITION
    assert "K_op" not in mechanism
    assert "K_op_definition" not in mechanism["meta"]
    assert "detector_count" not in mechanism["meta"]


def test_week2_changes_analysis_but_not_mechanism_graphs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _quick_dependence(monkeypatch)
    baseline = builder.load_training_boundary(_write_boundary(tmp_path / "baseline"))
    shifted = builder.load_training_boundary(
        _write_boundary(tmp_path / "shifted", week2_shift=25.0)
    )
    first = builder.build_graph_artifact(baseline, mode="mechanism_w1_to_w2")
    second = builder.build_graph_artifact(shifted, mode="mechanism_w1_to_w2")
    for key in ("W_road", "W_dist", "W_corr", "W_mi", "W_gran", "W_layer5"):
        assert first["meta"]["layer_sha256"][key] == second["meta"]["layer_sha256"][key]
    assert not np.array_equal(first["X_raw"], second["X_raw"])
    assert first["meta"]["graph_fingerprint"] != second["meta"]["graph_fingerprint"]


def test_validator_rejects_asymmetric_layer_and_fingerprint_tampering(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _quick_dependence(monkeypatch)
    boundary = builder.load_training_boundary(_write_boundary(tmp_path))
    artifact = builder.build_graph_artifact(boundary, mode="mechanism_w1_to_w2")
    asymmetric = copy.deepcopy(artifact)
    layer = asymmetric["W_road"].tolil()
    layer[0, 1] = float(layer[0, 1]) + 1.0
    asymmetric["W_road"] = layer.tocsr()
    with pytest.raises(builder.ContractError, match="exactly symmetric"):
        builder.validate_graph_artifact(asymmetric)
    forged = copy.deepcopy(artifact)
    forged["meta"]["identity_payload"]["mode"] = "deployment_all_train"
    with pytest.raises(builder.ContractError, match="fingerprint preimage"):
        builder.validate_graph_artifact(forged)


def test_exclusive_publish_is_idempotent_and_preserves_partial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _quick_dependence(monkeypatch)
    boundary = builder.load_training_boundary(_write_boundary(tmp_path / "input"))
    artifact = builder.build_graph_artifact(boundary, mode="mechanism_w1_to_w2")
    output = tmp_path / "output"
    first = builder.publish_artifact_exclusive(output, artifact)
    assert builder.publish_artifact_exclusive(output, artifact) == first
    loaded = pickle.loads(first.read_bytes())
    builder.validate_graph_artifact(loaded)
    stale_staging = output / (
        f".{first.name}.{artifact['meta']['graph_fingerprint']}.part"
    )
    os.link(first, stale_staging)
    with pytest.raises(builder.PartialArtifactError, match="UNKNOWN_OR_PARTIAL"):
        builder.publish_artifact_exclusive(output, artifact)
    stale_staging.unlink()

    another = tmp_path / "another"
    original_link = builder.os.link

    def fail_link(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise OSError("injected hard-link failure")

    monkeypatch.setattr(builder.os, "link", fail_link)
    with pytest.raises(builder.PartialArtifactError, match="UNKNOWN_OR_PARTIAL"):
        builder.publish_artifact_exclusive(another, artifact)
    monkeypatch.setattr(builder.os, "link", original_link)
    assert len(list(another.glob(".*.part"))) == 1
    assert not any(path.suffix == ".pkl" for path in another.iterdir())


def test_publish_entry_and_existing_conflict_are_partial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _quick_dependence(monkeypatch)
    boundary = builder.load_training_boundary(_write_boundary(tmp_path / "input"))
    artifact = builder.build_graph_artifact(boundary, mode="mechanism_w1_to_w2")
    output = tmp_path / "entry_failure"
    original_mkdir = builder._DirectoryAnchor.mkdir_child

    def fail_mkdir(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise OSError("injected mkdir entry failure")

    monkeypatch.setattr(builder._DirectoryAnchor, "mkdir_child", fail_mkdir)
    with pytest.raises(builder.PartialArtifactError, match="UNKNOWN_OR_PARTIAL"):
        builder.publish_artifact_exclusive(output, artifact)
    assert not output.exists()

    monkeypatch.setattr(builder._DirectoryAnchor, "mkdir_child", original_mkdir)
    conflict = tmp_path / "conflict"
    conflict.mkdir()
    final = conflict / builder.artifact_filename(artifact)
    final.write_bytes(b"different-content")
    with pytest.raises(builder.PartialArtifactError, match="UNKNOWN_OR_PARTIAL"):
        builder.publish_artifact_exclusive(conflict, artifact)
    assert final.read_bytes() == b"different-content"


def test_output_anchor_blocks_or_detects_directory_swap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _quick_dependence(monkeypatch)
    boundary = builder.load_training_boundary(_write_boundary(tmp_path / "input"))
    artifact = builder.build_graph_artifact(boundary, mode="mechanism_w1_to_w2")
    output = tmp_path / "output"
    moved = tmp_path / "output_moved"
    original_link = builder._DirectoryAnchor.link_exclusive
    attacked = False
    rename_denied = False
    replacement_created = False

    def attack_after_link(
        anchor: builder._DirectoryAnchor, source: str, target: str
    ) -> None:
        nonlocal attacked, rename_denied, replacement_created
        original_link(anchor, source, target)
        if not attacked:
            attacked = True
            try:
                os.rename(output, moved)
                output.mkdir()
                replacement_created = True
            except OSError:
                rename_denied = True

    monkeypatch.setattr(builder._DirectoryAnchor, "link_exclusive", attack_after_link)
    try:
        if os.name == "nt":
            published = builder.publish_artifact_exclusive(output, artifact)
            assert rename_denied
            assert published.is_file()
        else:
            with pytest.raises(builder.PartialArtifactError, match="UNKNOWN_OR_PARTIAL"):
                builder.publish_artifact_exclusive(output, artifact)
            assert replacement_created
    finally:
        if replacement_created:
            output.rmdir()
            os.rename(moved, output)
    assert attacked


def test_post_publish_identity_failure_is_partial_and_preserves_final(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _quick_dependence(monkeypatch)
    boundary = builder.load_training_boundary(_write_boundary(tmp_path / "input"))
    artifact = builder.build_graph_artifact(boundary, mode="mechanism_w1_to_w2")
    output = tmp_path / "output"
    original_assert = builder._DirectoryAnchor.assert_path_identity

    def fail_after_final(anchor: builder._DirectoryAnchor) -> None:
        original_assert(anchor)
        if anchor.path == output and output.exists() and any(output.glob("*.pkl")):
            raise builder.ContractError("injected post-publication identity failure")

    monkeypatch.setattr(builder._DirectoryAnchor, "assert_path_identity", fail_after_final)
    with pytest.raises(builder.PartialArtifactError, match="UNKNOWN_OR_PARTIAL"):
        builder.publish_artifact_exclusive(output, artifact)
    assert len(list(output.glob("*.pkl"))) == 1


def test_first_publish_entry_failure_is_unknown_partial(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    directory = _write_boundary(tmp_path)
    boundary = builder.load_training_boundary(directory)
    reviewed_self = "a" * 64
    monkeypatch.setattr(builder, "_self_sha256", lambda: reviewed_self)

    def fake_build(_boundary: object, *, mode: str) -> dict[str, object]:
        return {"meta": {"graph_fingerprint": hashlib.sha256(mode.encode()).hexdigest()}}

    def fail_first_publish(_directory: object, _artifact: object) -> Path:
        raise builder.ContractError("injected first publish entry failure")

    monkeypatch.setattr(builder, "build_graph_artifact", fake_build)
    monkeypatch.setattr(builder, "publish_artifact_exclusive", fail_first_publish)
    assert (
        builder.run(
            [
                "--training-graph-input",
                str(directory),
                "--output-directory",
                str(tmp_path / "out"),
                "--expected-self-sha256",
                reviewed_self,
                "--expected-input-manifest-sha256",
                boundary.manifest_file_sha256,
                "--write",
            ]
        )
        == 2
    )
    event = json.loads(capsys.readouterr().out)
    assert event == {
        "error_type": "PartialArtifactError",
        "event": "stage2_train_only_multilayer_v2_unknown_or_partial",
    }


def test_dual_publish_failure_after_first_success_is_unknown_partial(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    directory = _write_boundary(tmp_path)
    boundary = builder.load_training_boundary(directory)
    reviewed_self = "a" * 64
    monkeypatch.setattr(builder, "_self_sha256", lambda: reviewed_self)

    def fake_build(_boundary: object, *, mode: str) -> dict[str, object]:
        return {"meta": {"graph_fingerprint": hashlib.sha256(mode.encode()).hexdigest()}}

    calls = 0

    def fake_publish(_directory: object, _artifact: object) -> Path:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise builder.ContractError("injected second-output failure")
        return tmp_path / "first.pkl"

    monkeypatch.setattr(builder, "build_graph_artifact", fake_build)
    monkeypatch.setattr(builder, "publish_artifact_exclusive", fake_publish)
    assert (
        builder.run(
            [
                "--training-graph-input",
                str(directory),
                "--output-directory",
                str(tmp_path / "out"),
                "--expected-self-sha256",
                reviewed_self,
                "--expected-input-manifest-sha256",
                boundary.manifest_file_sha256,
                "--write",
            ]
        )
        == 2
    )
    event = json.loads(capsys.readouterr().out)
    assert calls == 2
    assert event == {
        "error_type": "PartialArtifactError",
        "event": "stage2_train_only_multilayer_v2_unknown_or_partial",
    }


def test_completion_emit_failure_after_both_publishes_is_unknown_partial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = _write_boundary(tmp_path)
    boundary = builder.load_training_boundary(directory)
    reviewed_self = "a" * 64
    monkeypatch.setattr(builder, "_self_sha256", lambda: reviewed_self)

    def fake_build(_boundary: object, *, mode: str) -> dict[str, object]:
        return {"meta": {"graph_fingerprint": hashlib.sha256(mode.encode()).hexdigest()}}

    published: list[str] = []

    def fake_publish(_directory: object, artifact: dict[str, object]) -> Path:
        fingerprint = str(artifact["meta"]["graph_fingerprint"])
        published.append(fingerprint)
        return tmp_path / f"{fingerprint}.pkl"

    emitted: list[dict[str, object]] = []

    def fail_complete_emit(payload: dict[str, object]) -> None:
        if payload["event"] == "stage2_train_only_multilayer_v2_complete":
            raise OSError("injected completion channel failure")
        emitted.append(dict(payload))

    monkeypatch.setattr(builder, "build_graph_artifact", fake_build)
    monkeypatch.setattr(builder, "publish_artifact_exclusive", fake_publish)
    monkeypatch.setattr(builder, "_emit_json", fail_complete_emit)
    assert (
        builder.run(
            [
                "--training-graph-input",
                str(directory),
                "--output-directory",
                str(tmp_path / "out"),
                "--expected-self-sha256",
                reviewed_self,
                "--expected-input-manifest-sha256",
                boundary.manifest_file_sha256,
                "--write",
            ]
        )
        == 2
    )
    assert len(published) == 2
    assert emitted[-1] == {
        "event": "stage2_train_only_multilayer_v2_unknown_or_partial",
        "error_type": "PartialArtifactError",
    }


def test_no_force_or_held_out_cli_surface() -> None:
    parser = builder.make_parser()
    destinations = {action.dest for action in parser._actions}
    assert "force" not in destinations
    assert not any(
        "validation" in name or "future" in name or "raw" == name for name in destinations
    )
    with pytest.raises(SystemExit):
        parser.parse_args(["--force"])
