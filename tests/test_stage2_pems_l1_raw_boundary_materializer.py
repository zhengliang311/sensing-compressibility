from __future__ import annotations

import gzip
import hashlib
import json
import os
import shutil
import stat
import uuid
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from scripts.revision import stage2_pems_l1_raw_boundary_materializer as materializer

ROOT = Path(__file__).resolve().parents[1]


def _hpc_workspace_marker() -> dict[str, str]:
    return {
        "schema": "sensing_compressibility_stage2_hpc_workspace_v1",
        "purpose": "pems_l1_formal_train_validation_future_boundary",
        "source_inventory_sha256": materializer.source_inventory_sha256(
            [materializer.source_record(spec) for spec in materializer.FIXED_SOURCE_SPECS]
        ),
    }


@pytest.fixture
def workspace_tmp():
    root = ROOT / "output" / f"pytest_raw_boundary_{uuid.uuid4().hex}"
    root.mkdir()
    try:
        yield root
    finally:

        def make_writable_then_retry(function, path, _error):
            os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
            function(path)

        shutil.rmtree(root, onerror=make_writable_then_retry)


def test_canonical_repo_accepts_exact_hpc_marker_when_git_is_unavailable(
    monkeypatch: pytest.MonkeyPatch, workspace_tmp: Path
) -> None:
    marker = workspace_tmp / ".sensing_compressibility_stage2_workspace.json"
    marker.write_text(json.dumps(_hpc_workspace_marker()), encoding="utf-8")
    monkeypatch.setattr(materializer, "REPO_ROOT", workspace_tmp)
    monkeypatch.chdir(workspace_tmp)

    def missing_git(*_args, **_kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(materializer.subprocess, "run", missing_git)
    materializer.verify_canonical_repo()
    monkeypatch.chdir(ROOT)


def test_canonical_repo_rejects_wrong_hpc_marker_when_git_is_unavailable(
    monkeypatch: pytest.MonkeyPatch, workspace_tmp: Path
) -> None:
    marker = _hpc_workspace_marker()
    marker["purpose"] = "different"
    (workspace_tmp / ".sensing_compressibility_stage2_workspace.json").write_text(
        json.dumps(marker), encoding="utf-8"
    )
    monkeypatch.setattr(materializer, "REPO_ROOT", workspace_tmp)
    monkeypatch.chdir(workspace_tmp)

    def missing_git(*_args, **_kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(materializer.subprocess, "run", missing_git)
    with pytest.raises(materializer.ContractError, match="workspace marker differs"):
        materializer.verify_canonical_repo()
    monkeypatch.chdir(ROOT)


def metadata(detector_ids: list[int]) -> materializer.DetectorMetadata:
    count = len(detector_ids)
    ids = np.asarray(detector_ids, dtype=np.int64)
    return materializer.DetectorMetadata(
        detector_ids=ids,
        latitude=np.linspace(37.0, 38.0, count),
        longitude=np.linspace(-122.0, -121.0, count),
        freeway=np.full(count, 101, dtype=np.int64),
        direction=np.asarray(["N"] * count, dtype="U8"),
        absolute_postmile=np.arange(count, dtype=np.float64),
        district=np.full(count, 4, dtype=np.int64),
        lanes=np.full(count, 4.0),
    )


def raw_block(
    detector_ids: list[int],
    start: str,
    values: np.ndarray,
    mask: np.ndarray,
) -> materializer.RawBlock:
    target = np.asarray(values, dtype=np.float64).copy()
    observed = np.asarray(mask, dtype=np.bool_).copy()
    target[~observed] = np.nan
    timestamps = pd.date_range(start, periods=len(target), freq="5min")
    percent = np.where(observed, 100.0, 0.0).astype(np.float32)
    return materializer.RawBlock(
        detector_ids=np.asarray(detector_ids, dtype=np.int64),
        timestamps_us=timestamps.to_numpy(dtype="datetime64[us]").astype(np.int64),
        target_flow=target,
        observation_mask=observed,
        percent_observed=percent,
    )


def small_prepared(
    *,
    ids: list[int] | None = None,
    future_mask: np.ndarray | None = None,
    validation_level: float = 1_000_000.0,
) -> materializer.PreparedBoundary:
    detector_ids = ids or [30, 10, 20]
    train_values = np.array(
        [
            [1.0, 10.0, 100.0],
            [2.0, 20.0, 200.0],
            [3.0, 30.0, 300.0],
            [4.0, 40.0, 400.0],
            [5.0, 50.0, 500.0],
            [6.0, 60.0, 600.0],
            [7.0, 70.0, 700.0],
            [8.0, 80.0, 800.0],
            [9.0, 90.0, 900.0],
            [10.0, 100.0, 1000.0],
        ]
    )
    train_mask = np.ones_like(train_values, dtype=np.bool_)
    train_mask[-2:, 0] = False
    validation_values = np.full((4, 3), validation_level)
    validation_mask = np.ones_like(validation_values, dtype=np.bool_)
    future_values = np.full((4, 3), 2_000_000.0)
    if future_mask is None:
        future_mask = np.ones_like(future_values, dtype=np.bool_)
    return materializer.prepare_boundary(
        metadata(detector_ids),
        raw_block(detector_ids, "2026-04-13", train_values, train_mask),
        raw_block(detector_ids, "2026-04-14", validation_values, validation_mask),
        raw_block(detector_ids, "2026-04-15", future_values, future_mask),
        eligibility_fraction=0.70,
    )


def fixed_shape_prepared() -> materializer.PreparedBoundary:
    ids = [400002, 400001]
    train_values = np.tile(np.array([[5.0, 10.0]]), (materializer.TRAIN_ROWS, 1))
    train_values[:, 0] += np.arange(materializer.TRAIN_ROWS) % 7
    train_values[:, 1] += np.arange(materializer.TRAIN_ROWS) % 11
    validation_values = np.tile(np.array([[8.0, 12.0]]), (materializer.VALIDATION_ROWS, 1))
    future_values = np.tile(np.array([[9.0, 13.0]]), (materializer.FUTURE_ROWS, 1))
    return materializer.prepare_boundary(
        metadata(ids),
        raw_block(ids, materializer.START_DATE, train_values, np.ones_like(train_values, bool)),
        raw_block(
            ids,
            materializer.VALIDATION_START_DATE,
            validation_values,
            np.ones_like(validation_values, bool),
        ),
        raw_block(
            ids,
            materializer.FUTURE_START_DATE,
            future_values,
            np.ones_like(future_values, bool),
        ),
    )


def synthetic_source_records() -> list[dict[str, object]]:
    return [materializer.source_record(spec) for spec in materializer.FIXED_SOURCE_SPECS]


def collect_keys(value: object) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {key for nested in value.values() for key in collect_keys(nested)}
    if isinstance(value, list):
        return {key for nested in value for key in collect_keys(nested)}
    return set()


def test_fixed_inventory_and_split_are_explicit() -> None:
    assert len(materializer.FIXED_SOURCE_SPECS) == 29
    assert sum(spec.role == "metadata" for spec in materializer.FIXED_SOURCE_SPECS) == 1
    assert sum(spec.role == "training" for spec in materializer.FIXED_SOURCE_SPECS) == 14
    assert sum(spec.role == "validation" for spec in materializer.FIXED_SOURCE_SPECS) == 7
    assert sum(spec.role == "future" for spec in materializer.FIXED_SOURCE_SPECS) == 7
    assert materializer.SPLIT_POLICY_SHA256 == materializer.canonical_sha256(
        materializer.SPLIT_POLICY
    )


def test_cutoff_crossing_gap_cannot_be_backfilled_by_later_blocks() -> None:
    prepared = small_prepared()
    selected_ids = prepared.detector_metadata.detector_ids.tolist()
    index = selected_ids.index(30)
    observed_training = np.log1p(np.arange(1.0, 9.0))
    expected_impute = np.median(observed_training)
    assert prepared.train_impute_log1p[index] == pytest.approx(expected_impute)
    expected_z = (
        expected_impute - prepared.train_center_log1p[index]
    ) / prepared.train_scale_log1p[index]
    assert np.all(prepared.train_model_input_z[-2:, index] == pytest.approx(expected_z))
    assert not np.any(prepared.train_model_input_z[-2:, index] == np.log1p(1_000_000.0))


def test_future_missingness_cannot_change_training_universe_signal_or_manifest() -> None:
    all_observed = small_prepared()
    future_missing = small_prepared(
        future_mask=np.zeros((4, 3), dtype=np.bool_),
        validation_level=9_000_000.0,
    )
    assert np.array_equal(
        all_observed.detector_metadata.detector_ids,
        future_missing.detector_metadata.detector_ids,
    )
    assert np.array_equal(
        all_observed.train_model_input_z,
        future_missing.train_model_input_z,
    )
    assert np.array_equal(
        all_observed.train_impute_log1p,
        future_missing.train_impute_log1p,
    )
    sources_a = [
        {"path": "meta", "bytes": 1, "sha256": "1" * 64, "role": "metadata", "date": None},
        {"path": "train", "bytes": 1, "sha256": "2" * 64, "role": "training", "date": "t"},
        {"path": "validation", "bytes": 1, "sha256": "3" * 64, "role": "validation", "date": "v"},
        {"path": "future", "bytes": 1, "sha256": "4" * 64, "role": "future", "date": "f"},
    ]
    sources_b = [dict(record) for record in sources_a]
    sources_b[-1]["sha256"] = "5" * 64
    manifest_a = materializer.build_training_graph_manifest(
        all_observed, sources_a, script_sha256="a" * 64
    )
    manifest_b = materializer.build_training_graph_manifest(
        future_missing, sources_b, script_sha256="b" * 64
    )
    assert materializer.canonical_json_bytes(manifest_a) == materializer.canonical_json_bytes(
        manifest_b
    )
    assert all(record["role"] in {"metadata", "training"} for record in manifest_a["source_files"])
    assert manifest_a["full_materializer_identity_included"] is False
    assert "materializer_sha256" not in manifest_a


def test_training_manifest_rejects_nontraining_artifact_inventory() -> None:
    prepared = small_prepared()
    with pytest.raises(materializer.ContractError, match="artifact inventory is not exact"):
        materializer.build_training_graph_manifest(
            prepared,
            [],
            script_sha256="a" * 64,
            artifacts={
                "future_target_flow.npy": {
                    "semantic_sha256": "f" * 64,
                }
            },
        )


def test_detector_order_and_equal_count_ties_are_deterministic() -> None:
    prepared = small_prepared(ids=[30, 10, 20])
    assert prepared.detector_metadata.detector_ids.tolist() == [10, 20, 30]
    assert prepared.eligibility_rank_detector_ids.tolist() == [10, 20, 30]
    counts = np.array([8, 8, 8])
    assert materializer.rank_training_candidates(np.array([30, 10, 20]), counts).tolist() == [
        10,
        20,
        30,
    ]


def test_daily_parser_preserves_quality_and_exposes_only_fully_observed_targets() -> None:
    rows = [
        "04/13/2026 00:00:00,10,4,101,N,ML,.4,40,100,12",
        "04/13/2026 00:00:00,20,4,101,N,ML,.4,40,0,99",
        "04/13/2026 00:05:00,10,4,101,N,ML,.4,0,100,13",
        "04/13/2026 00:05:00,20,4,101,N,ML,.4,40,100,14",
    ]
    payload = gzip.compress(("\n".join(rows) + "\n").encode("utf-8"))
    block = materializer.parse_daily_raw(payload, day="2026-04-13", detector_ids=np.array([10, 20]))
    assert block.observation_mask[:2].tolist() == [[True, False], [False, True]]
    assert block.target_flow[0, 0] == 12
    assert np.isnan(block.target_flow[0, 1])
    assert block.percent_observed[0].tolist() == [100.0, 0.0]


def test_metadata_parser_selects_and_canonically_sorts_mainline_detectors() -> None:
    payload = (
        b"ID\tFwy\tDir\tDistrict\tAbs_PM\tLatitude\tLongitude\tType\tLanes\n"
        b"20\t101\tN\t4\t2.0\t37.2\t-122.2\tML\t4\n"
        b"30\t101\tN\t4\t3.0\t37.3\t-122.3\tOR\t1\n"
        b"10\t101\tS\t4\t1.0\t37.1\t-122.1\tML\t3\n"
    )
    parsed = materializer.parse_detector_metadata(payload)
    assert parsed.detector_ids.tolist() == [10, 20]
    assert parsed.direction.tolist() == ["S", "N"]
    assert parsed.lanes.tolist() == [3.0, 4.0]


def test_metadata_parser_rejects_fractional_lane_count() -> None:
    payload = (
        b"ID\tFwy\tDir\tDistrict\tAbs_PM\tLatitude\tLongitude\tType\tLanes\n"
        b"10\t101\tS\t4\t1.0\t37.1\t-122.1\tML\t3.5\n"
    )
    with pytest.raises(materializer.ContractError, match="integer-positive"):
        materializer.parse_detector_metadata(payload)


def test_daily_parser_does_not_round_partial_quality_up_to_fully_observed() -> None:
    rows = [
        "04/13/2026 00:00:00,10,4,101,N,ML,.4,40,99.9999999,12",
        "04/13/2026 00:05:00,10,4,101,N,ML,.4,40,100,13",
    ]
    payload = gzip.compress(("\n".join(rows) + "\n").encode("utf-8"))
    block = materializer.parse_daily_raw(payload, day="2026-04-13", detector_ids=np.array([10]))
    assert block.observation_mask[:2, 0].tolist() == [False, True]
    assert block.percent_observed[0, 0] == pytest.approx(99.9999999)
    assert block.percent_observed[0, 0] != materializer.FULLY_OBSERVED_PERCENT
    assert np.isnan(block.target_flow[0, 0])


@pytest.mark.parametrize(
    "rows, message",
    [
        (
            [
                "04/13/2026 00:00:00,10,4,101,N,ML,.4,40,100,12",
                "04/13/2026 00:00:00,10,4,101,N,ML,.4,40,100,13",
            ],
            "duplicate detector/timestamp",
        ),
        (
            ["04/13/2026 00:01:00,10,4,101,N,ML,.4,40,100,12"],
            "off-grid",
        ),
    ],
)
def test_daily_parser_rejects_ambiguous_or_off_grid_rows(
    rows: list[str], message: str
) -> None:
    payload = gzip.compress(("\n".join(rows) + "\n").encode("utf-8"))
    with pytest.raises(materializer.ContractError, match=message):
        materializer.parse_daily_raw(
            payload,
            day="2026-04-13",
            detector_ids=np.array([10]),
        )


def test_prepare_boundary_rejects_partial_quality_marked_as_observed() -> None:
    ids = [10]
    target = np.array([[1.0], [2.0]])
    mask = np.ones_like(target, dtype=np.bool_)
    compromised = raw_block(ids, "2026-04-13", target, mask)
    compromised.percent_observed[0, 0] = 99.0
    clean_validation = raw_block(ids, "2026-04-14", target, mask)
    clean_future = raw_block(ids, "2026-04-15", target, mask)
    with pytest.raises(materializer.ContractError, match="not fully observed"):
        materializer.prepare_boundary(
            metadata(ids),
            compromised,
            clean_validation,
            clean_future,
        )


def test_source_hash_drift_fails_before_trusted_use(workspace_tmp: Path) -> None:
    path = workspace_tmp / "source.bin"
    payload = b"fixed-source"
    path.write_bytes(payload)
    spec = materializer.SourceSpec(
        relative_path="source.bin",
        byte_count=len(payload),
        sha256=hashlib.sha256(payload).hexdigest(),
        role="training",
        date="2026-04-13",
    )
    assert materializer.read_source_bytes_exact(spec, base=workspace_tmp) == payload
    path.write_bytes(b"drift-source")
    with pytest.raises(materializer.ContractError, match="SHA-256 drift"):
        materializer.read_source_bytes_exact(spec, base=workspace_tmp)


def test_short_write_is_preserved_and_retry_is_blocked(workspace_tmp: Path, monkeypatch) -> None:
    target = workspace_tmp / "partial.json"
    original_write = os.write
    calls = 0

    def fail_after_first(descriptor, payload):
        nonlocal calls
        calls += 1
        if calls == 1:
            return original_write(descriptor, payload[:1])
        raise OSError("injected short write")

    monkeypatch.setattr(materializer.os, "write", fail_after_first)
    with pytest.raises(materializer.PartialArtifactError, match="UNKNOWN_OR_PARTIAL"):
        materializer.write_json_exclusive(target, {"ok": True}, root=workspace_tmp)
    assert target.exists()
    with pytest.raises(materializer.ContractError, match="already exists"):
        materializer.write_json_exclusive(target, {"ok": True}, root=workspace_tmp)


def test_close_failure_after_fsync_is_reported_as_unknown_partial(
    workspace_tmp: Path, monkeypatch
) -> None:
    target = workspace_tmp / "close-uncertain.json"
    original_close = os.close

    def close_then_report_failure(descriptor):
        original_close(descriptor)
        raise OSError("injected close write-back failure")

    monkeypatch.setattr(materializer.os, "close", close_then_report_failure)
    with pytest.raises(materializer.PartialArtifactError, match="UNKNOWN_OR_PARTIAL"):
        materializer.write_json_exclusive(target, {"ok": True}, root=workspace_tmp)
    assert target.exists()


def test_existing_symlink_is_never_followed_or_overwritten(workspace_tmp: Path) -> None:
    target_payload = workspace_tmp / "symlink-target.json"
    target_payload.write_text("sentinel", encoding="utf-8")
    output_link = workspace_tmp / "output-link.json"
    try:
        output_link.symlink_to(target_payload)
    except OSError as exc:
        pytest.skip(f"symlinks unavailable in test environment: {exc}")
    with pytest.raises(materializer.ContractError, match="already exists"):
        materializer.write_json_exclusive(output_link, {"changed": True}, root=workspace_tmp)
    assert target_payload.read_text(encoding="utf-8") == "sentinel"


def test_writer_rejects_declared_root_escape_before_creation(workspace_tmp: Path) -> None:
    escaped = workspace_tmp.parent / f"escaped-{uuid.uuid4().hex}.json"
    traversal = workspace_tmp / ".." / escaped.name
    with pytest.raises(materializer.ContractError, match="non-canonical|escapes"):
        materializer.write_json_exclusive(traversal, {"changed": True}, root=workspace_tmp)
    assert not escaped.exists()


def test_reviewed_code_mismatch_blocks_before_output_creation(workspace_tmp: Path) -> None:
    output = workspace_tmp / "boundary"
    with pytest.raises(materializer.ContractError, match="reviewed pre-write"):
        materializer.materialize(
            fixed_shape_prepared(),
            synthetic_source_records(),
            output=output,
            expected_script_sha256="0" * 64,
        )
    assert not output.exists()


def test_non_hpc_context_blocks_full_write_before_output_creation(
    workspace_tmp: Path, monkeypatch
) -> None:
    output = workspace_tmp / "boundary"
    reviewed = materializer.anchored_file_sha256(Path(materializer.__file__))

    def reject_context() -> None:
        raise materializer.ContractError("injected non-HPC context")

    monkeypatch.setattr(materializer, "verify_compute_context", reject_context)
    with pytest.raises(materializer.ContractError, match="non-HPC"):
        materializer.materialize(
            fixed_shape_prepared(),
            synthetic_source_records(),
            output=output,
            expected_script_sha256=reviewed,
        )
    assert not output.exists()


@pytest.mark.parametrize(
    "poison",
    ["train_impute_log1p", "train_center_log1p", "train_scale_log1p", "validation_model_input_z"],
)
def test_write_boundary_recomputes_training_statistics_and_transforms(
    workspace_tmp: Path, poison: str
) -> None:
    output = workspace_tmp / f"boundary-{poison}"
    prepared = fixed_shape_prepared()
    poisoned_value = np.asarray(getattr(prepared, poison)).copy()
    poisoned_value.flat[0] += 1.0
    prepared = replace(prepared, **{poison: poisoned_value})
    reviewed = materializer.anchored_file_sha256(Path(materializer.__file__))
    with pytest.raises(materializer.ContractError, match="not training-derived|frozen training"):
        materializer.materialize(
            prepared,
            synthetic_source_records(),
            output=output,
            expected_script_sha256=reviewed,
        )
    assert not output.exists()


def test_write_boundary_recomputes_selected_eligibility_from_training_mask(
    workspace_tmp: Path,
) -> None:
    output = workspace_tmp / "boundary-poisoned-eligibility"
    prepared = fixed_shape_prepared()
    candidate_counts = prepared.candidate_training_observed_counts - 1
    selected_counts = prepared.eligibility_observed_counts - 1
    prepared = replace(
        prepared,
        candidate_training_observed_counts=candidate_counts,
        eligibility_observed_counts=selected_counts,
    )
    reviewed = materializer.anchored_file_sha256(Path(materializer.__file__))
    with pytest.raises(materializer.ContractError, match="training mask"):
        materializer.materialize(
            prepared,
            synthetic_source_records(),
            output=output,
            expected_script_sha256=reviewed,
        )
    assert not output.exists()


def test_live_source_drift_blocks_before_output_creation(workspace_tmp: Path, monkeypatch) -> None:
    output = workspace_tmp / "boundary"
    reviewed = materializer.anchored_file_sha256(Path(materializer.__file__))
    records = synthetic_source_records()
    drifted = [dict(record) for record in records]
    drifted[-1]["sha256"] = "f" * 64
    monkeypatch.setattr(materializer, "verify_compute_context", lambda: None)
    monkeypatch.setattr(materializer, "inventory_sources", lambda: drifted)
    with pytest.raises(materializer.ContractError, match="immediately before write"):
        materializer.materialize(
            fixed_shape_prepared(),
            records,
            output=output,
            expected_script_sha256=reviewed,
        )
    assert not output.exists()


def test_generic_failure_after_root_creation_is_unknown_partial(
    workspace_tmp: Path, monkeypatch
) -> None:
    output = workspace_tmp / "boundary"
    reviewed = materializer.anchored_file_sha256(Path(materializer.__file__))
    records = synthetic_source_records()

    def fail_writer(*_args, **_kwargs):
        raise RuntimeError("injected writer failure")

    monkeypatch.setattr(materializer, "write_npy_exclusive", fail_writer)
    monkeypatch.setattr(materializer, "verify_compute_context", lambda: None)
    monkeypatch.setattr(materializer, "inventory_sources", lambda: records)
    with pytest.raises(materializer.PartialMaterializationError, match="UNKNOWN_OR_PARTIAL"):
        materializer.materialize(
            fixed_shape_prepared(),
            records,
            output=output,
            expected_script_sha256=reviewed,
        )
    assert output.is_dir()
    assert not (output / "complete.json").exists()


def test_root_identity_check_failure_is_unknown_partial(
    workspace_tmp: Path, monkeypatch
) -> None:
    output = workspace_tmp / "boundary"
    reviewed = materializer.anchored_file_sha256(Path(materializer.__file__))
    records = synthetic_source_records()
    original_lstat = os.lstat

    def fail_new_root_identity(path):
        if Path(path) == output and output.exists():
            raise OSError("injected post-mkdir identity failure")
        return original_lstat(path)

    monkeypatch.setattr(materializer, "verify_compute_context", lambda: None)
    monkeypatch.setattr(materializer, "inventory_sources", lambda: records)
    monkeypatch.setattr(materializer.os, "lstat", fail_new_root_identity)
    with pytest.raises(materializer.PartialMaterializationError, match="UNKNOWN_OR_PARTIAL"):
        materializer.materialize(
            fixed_shape_prepared(),
            records,
            output=output,
            expected_script_sha256=reviewed,
        )
    assert output.is_dir()
    assert not (output / "complete.json").exists()


def test_materialized_manifests_have_one_way_identity_boundaries(
    workspace_tmp: Path, monkeypatch
) -> None:
    output = workspace_tmp / "boundary"
    reviewed = materializer.anchored_file_sha256(Path(materializer.__file__))
    records = synthetic_source_records()
    monkeypatch.setattr(materializer, "verify_compute_context", lambda: None)
    monkeypatch.setattr(materializer, "inventory_sources", lambda: records)
    result = materializer.materialize(
        fixed_shape_prepared(),
        records,
        output=output,
        expected_script_sha256=reviewed,
    )
    assert result["write_performed"] is True
    training = json.loads((output / "training_graph_input/manifest.json").read_text())
    validation = json.loads((output / "validation_visible/manifest.json").read_text())
    future = json.loads((output / "sealed_future_preparatory/manifest.json").read_text())
    audit = json.loads(
        (output / "audit_not_for_model_process/source_inventory_manifest.json").read_text()
    )
    complete = json.loads((output / "complete.json").read_text())
    assert {record["role"] for record in training["source_files"]} == {
        "metadata",
        "training",
    }
    assert not any(record["role"] == "validation" for record in training["source_files"])
    assert not any(record["role"] == "future" for record in validation["source_files"])
    assert validation["future_observation_identity_included"] is False
    assert training["full_materializer_identity_included"] is False
    assert validation["full_materializer_identity_included"] is False
    assert training["detector_contract"]["availability_selection_bias_must_be_reported"] is True
    assert "materializer_sha256" not in training
    assert "materializer_sha256" not in validation
    assert audit["materializer_sha256"] == reviewed
    assert future["future_observation_identity_included"] is True
    assert future["preparatory_only"] is True
    assert future["os_level_isolation_established"] is False
    assert complete["canonical_manifest_published_last"] is True
    assert validation["formal_runner_allowed_input_directories"] == [
        "training_graph_input",
        "validation_visible",
    ]
    assert "full_source_inventory" not in collect_keys(validation)
    assert "full_source_inventory" not in collect_keys(training)
    assert not any("future_target" in key for key in training["artifacts"])
    training_names = {
        path.name for path in (output / "training_graph_input").iterdir() if path.is_file()
    }
    assert not any(name.startswith("validation_") for name in training_names)
    assert not any(name.startswith("future_") for name in training_names)

    before = {
        path.relative_to(output).as_posix(): path.read_bytes()
        for path in output.rglob("*")
        if path.is_file()
    }
    with pytest.raises(materializer.ContractError, match="already exists"):
        materializer.materialize(
            fixed_shape_prepared(),
            synthetic_source_records(),
            output=output,
            expected_script_sha256=reviewed,
        )
    after = {
        path.relative_to(output).as_posix(): path.read_bytes()
        for path in output.rglob("*")
        if path.is_file()
    }
    assert after == before
