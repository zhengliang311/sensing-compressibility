"""First L0-only contracts: independent qualification, fit-only statistics and14-source reuse."""
import ast
import datetime
import json
from pathlib import Path
import shlex
import sys
import types
from unittest.mock import Mock, patch

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import stage1b_pems_l0_training_boundary_adapter_20261018 as adapter
import run_stage1b_pems_l0_training_boundary_20261018 as worker
import prepare_submit_stage1b_pems_l0_boundary_once_20261018 as control
import stage2_pems_l1_raw_boundary_materializer as core


def fixture():
    ids = np.asarray([1, 2, 3], dtype=np.int64)
    metadata = core.DetectorMetadata(ids, np.asarray([37., 37.1, 37.2]), np.asarray([-122., -122.1, -122.2]),
        np.full(3, 101, dtype=np.int64), np.asarray(["N", "N", "S"]), np.asarray([1., 2., 3.]),
        np.full(3, 4, dtype=np.int64), np.full(3, 3.))
    mask = np.zeros((20, 3), dtype=bool)
    mask[:8, 0], mask[:, 1], mask[10:, 2] = True, True, True
    target = np.where(mask, np.arange(60, dtype=float).reshape(20, 3) + 1., np.nan)
    ticks = np.datetime64("2026-04-13", "us").astype(np.int64) + np.arange(20, dtype=np.int64) * 300000000
    return metadata, core.RawBlock(ids, ticks, target, mask, np.where(mask, 100., 50.))


def test_early_qualifying_full_failing_candidate_has_an_independent_early_axis():
    metadata, raw = fixture()
    full, full_summary = adapter.prepare_view(metadata, raw, fitting_rows=20, held_stop=20, core=core)
    early, early_summary = adapter.prepare_view(metadata, raw, fitting_rows=10, held_stop=20, core=core)
    assert full["detector_ids.npy"].tolist() == [2]
    assert early["detector_ids.npy"].tolist() == [1, 2]
    assert (full_summary["minimum_fitting_observed_count"], early_summary["minimum_fitting_observed_count"]) == (14, 7)
    assert full["candidate_detector_ids.npy"].tolist() == early["candidate_detector_ids.npy"].tolist() == [1, 2, 3]
    assert not full_summary["inherited_L1_935_station_filter"]


def test_later_training_values_cannot_change_early_qualification_or_preprocessing():
    metadata, raw = fixture()
    original, _ = adapter.prepare_view(metadata, raw, fitting_rows=10, held_stop=20, core=core)
    changed_values = raw.target_flow.copy()
    changed_values[10:] = np.where(raw.observation_mask[10:], changed_values[10:] * 10000, np.nan)
    changed = core.RawBlock(raw.detector_ids, raw.timestamps_us, changed_values, raw.observation_mask, raw.percent_observed)
    result, _ = adapter.prepare_view(metadata, changed, fitting_rows=10, held_stop=20, core=core)
    for name in ("detector_ids.npy", "train_center_log1p.npy", "train_scale_log1p.npy", "train_impute_log1p.npy", "train_model_input_z.npy"):
        np.testing.assert_array_equal(original[name], result[name])
    assert not np.array_equal(original["held_training_model_input_z.npy"], result["held_training_model_input_z.npy"])
    assert np.isnan(original["held_training_target_flow.npy"][:, 0]).all()
    assert not original["held_training_observed.npy"][:, 0].any()


def test_original14_training_source_paths_are_parsed_once_not_once_per_view():
    scope = control.source_specification()
    seen = []
    metadata = types.SimpleNamespace(detector_ids=np.asarray(scope["static_candidate_ids"]))
    pure = types.SimpleNamespace(parse_daily_raw=Mock(return_value="day"), concatenate_daily_blocks=Mock(return_value="all14"))
    chosen = types.SimpleNamespace(select_us101_metadata=Mock(return_value=metadata))
    content = {scope["metadata_path"]: b"static", **{item["path"]: b"day" for item in scope["training_sources"]}}
    scope = dict(scope, training_sources=[dict(item, bytes=3) for item in scope["training_sources"]])
    def read(path):
        seen.append(path.as_posix())
        return content[path.as_posix()]
    with patch.object(Path, "read_bytes", read):
        assert worker.load_training_inputs(scope, pure, chosen) == (metadata, "all14")
    assert len(seen) == 15 and len(set(seen)) == 15 and pure.parse_daily_raw.call_count == 14
    assert [call.kwargs["day"] for call in pure.parse_daily_raw.call_args_list] == [
        str(datetime.date(2026, 4, 13) + datetime.timedelta(days=i)) for i in range(14)]
    assert not any("2026_04_27" in path or "2026_05_" in path for path in seen)


def test_source_spec_rejects_a_future_role_before_numeric_loading():
    scope = control.source_specification()
    scope["training_sources"][0]["role"] = "future"
    with patch.object(Path, "read_text", return_value=json.dumps(scope)):
        with pytest.raises(RuntimeError, match="training-only source specification"):
            worker.read_scope(Path("synthetic_source_scope.json"))


def test_new_bundle_ast_and_one_shared_boundary_queue_contract():
    wire, inventory = control.source_batch()
    assert [item["name"] for item in inventory] == list(control.NAMES) + ["source_scope.json"]
    assert len(wire) < 65536 and len(json.loads(wire)) == 3
    assert len(control.source_specification()["training_sources"]) == 14
    for name in (*control.NAMES, Path(control.__file__).name):
        ast.parse((control.LOCAL / "scripts/revision" / name).read_text(encoding="utf-8"), feature_version=(3, 10))
    ast.parse(control.INSTALL_SOURCE, feature_version=(3, 10))
    ast.parse(control.NODE_SOURCE, feature_version=(3, 10))
    task = control.task_description(control.NODES)
    assert shlex.split(task["command"])[-3:] == ["--source-scope", control.SNAPSHOT + "/source_scope.json", "--write"]
    assert (task["cpu_cores"], task["ram_mib"], task["max_auto_retry"], task["result_sync"]) == (1, 4096, 0, False)
    assert [task["argv"][i + 1] for i, value in enumerate(task["argv"]) if value == "--allowed-node"] == list(control.NODES)
    assert "--protect-from-auto-eviction" in task["argv"] and "--skip-launch-staging" in task["argv"]
    assert "--result-dir" not in task["argv"] and "--require-node" not in task["argv"]
