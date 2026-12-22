"""First synthetic contracts for the new traffic-only graph connection."""
import ast
from pathlib import Path
import shlex
import subprocess
import sys
from unittest.mock import Mock, patch

import numpy as np
import pytest
import scipy.sparse as sp

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import stage1b_webtris_traffic_graph_adapter_20261018 as adapter
import prepare_submit_stage1b_webtris_traffic_graph_once_20261018 as control


def test_missing_marker_stays_isolated_without_changing_physical_axis():
    matrix = adapter.road_marker_proxy(np.asarray(["M25"] * 4), np.asarray(["CW"] * 4),
                                       np.asarray([10., np.nan, 20., 30.]))
    assert matrix.shape == (4, 4) and matrix[1].nnz == 0 and matrix[:, 1].nnz == 0
    assert matrix[0, 2] == pytest.approx(np.exp(-.5)) and matrix[2, 3] > 0


def test_fitting_rows_and_traffic_estimator_parameters_are_not_air_parameters():
    rows, nodes = 1344, 4
    signal = np.arange(rows * nodes, dtype=np.float64).reshape(rows, nodes)
    ticks = np.datetime64("2024-01-01", "us").astype(np.int64) + np.arange(rows, dtype=np.int64) * 900000000
    metadata = {"node_ids.npy": np.asarray(["a", "b", "c", "d"]),
                "coordinates_lat_lon.npy": np.asarray([[51., 0.], [51., .1], [51., .2], [51., .3]]),
                "route.npy": np.asarray(["M25"] * nodes), "direction.npy": np.asarray(["CW"] * nodes),
                "chain_pos.npy": np.asarray([10., np.nan, 20., 30.])}
    road, geo, other = [sp.csr_matrix(np.ones((nodes, nodes)) - np.eye(nodes)) * value for value in (1., 2., 3.)]
    with patch.object(Path, "is_dir", return_value=True), \
            patch.object(adapter, "road_marker_proxy", return_value=road), \
            patch.object(adapter, "physical_distance_knn", return_value=geo), \
            patch.object(adapter, "correlation_pearson", return_value=other) as corr, \
            patch.object(adapter.estimators, "checkpointed_screened_mutual_information", return_value=other) as mi, \
            patch.object(adapter.estimators, "checkpointed_screened_granger", return_value=other) as gran, \
            patch.object(adapter, "construct_node_structure", return_value=(other, {}, {})):
        result = adapter.build_training_graph(signal, ticks, metadata, workspace=Path("synthetic-owned"), jobs=4)
    assert [len(call.args[0]) for call in corr.call_args_list] == [1344, 672, 672]
    assert mi.call_args.args[0] is signal and gran.call_args.args[0] is signal
    assert mi.call_args.kwargs == dict(ckpt_dir=Path("synthetic-owned"), physical_graphs=[road, geo],
        pearson_screen_k=100, k_neighbors=5, k=8, n_jobs=4, batch_size=16)
    assert gran.call_args.kwargs == dict(ckpt_dir=Path("synthetic-owned"), physical_graphs=[road, geo],
        pearson_screen_k=100, max_lag=3, alpha=.05, n_jobs=4, batch_size=8)
    assert result.summary["granger_lag_minutes"] == 45
    assert result.summary["weekly_slice_rows"] == [[0, 672], [672, 1344]]
    assert not result.summary["held_block_read"] and not result.summary["validation_or_future_read"]


def test_new_five_layer_composition_does_not_weight_geographic_candidate_graph():
    a = sp.csr_matrix([[0., 1., .3], [1., 0., .6], [.3, .6, 0.]])
    layers = {name: a.copy() for name in ("W_road", "W_corr", "W_mi", "W_gran")}
    layers.update(W_dist=sp.eye(3, format="csr"), W_layer5=[a.copy(), a.copy()])
    operator, arrays, summary = adapter.construct_node_structure(layers,
        np.asarray([[0., 2., 3.], [2., 0., 4.], [1., 4., 0.], [4., 1., 2.]]))
    names = {name for component in summary["operator_construction"]["components"]
             for name in component["logical_component_names"]}
    assert names == {"W_road", "W_corr", "W_mi", "W_gran", "W_layer5"}
    assert operator.shape == (3, 3) and arrays["node_basis.npy"].shape == (3, 3)
    assert summary["complete_spectrum"] and summary["epsilon"] == .05 and summary["resolved"]
    assert summary["K_op"] in summary["certified_eigenspace_block_ends"]


def test_exact_new_sources_ast_pool_budget_and_no_payload_preparation():
    for name in (*control.NAMES, Path(control.__file__).name):
        ast.parse((control.LOCAL / "scripts/revision" / name).read_text(encoding="utf-8"), feature_version=(3, 10))
    ast.parse(control.INSTALL_SOURCE, feature_version=(3, 10))
    tree = ast.parse(control.NODE_SOURCE, feature_version=(3, 10))
    imports = {alias.name for item in ast.walk(tree) if isinstance(item, ast.Import) for alias in item.names}
    assert imports == {"json", "os", "pathlib", "socket", "sys"}
    assert "np.load" not in control.NODE_SOURCE and "numpy" not in control.NODE_SOURCE
    for view in control.VIEWS:
        command = control.worker_command(view)
        argv = control.submission_argv(view, command)
        assert control.SNAPSHOT + ":" + control.SHARED in command
        assert shlex.split(command)[-5:] == ["--view", view, "--jobs", "4", "--write"]
        assert argv[argv.index("--cpu") + 1] == "4" and argv[argv.index("--ram-mb") + 1] == "8192"
        assert argv[argv.index("--max-auto-retry") + 1] == "0"
        assert [argv[i + 1] for i, value in enumerate(argv) if value == "--allowed-node"] == list(control.NODES)
        assert "--result-dir" not in argv and "--require-node" not in argv


def test_first_incomplete_node_scope_stops_before_later_nodes_or_cli():
    inventory = [dict(name=name, bytes=1) for name in control.NAMES]
    session = Mock()
    session.__enter__, session.__exit__ = Mock(return_value=session), Mock(return_value=False)
    replies = [dict(state="NEW_WEBTRIS_GRAPH_TWO_SOURCES_INSTALLED_ONLY", installed=inventory,
                    copied_byte_comparison=True), dict(state="WRONG_SCOPE")]
    with patch.object(control, "source_members", return_value=([], inventory)), \
            patch.object(control, "exact_queue_matches", return_value=[]), patch.object(control, "save") as save, \
            patch.object(control, "KeyObservationSession", return_value=session), \
            patch.object(control, "request", side_effect=replies) as request, \
            patch.object(control.subprocess, "run") as cli:
        with pytest.raises(RuntimeError, match="node binding incomplete"):
            control.prepare()
    assert request.call_count == 2 and request.call_args.kwargs["node"] == "node001"
    assert not any(call.args[0] == "prepared" for call in save.call_args_list)
    cli.assert_not_called()


def test_first_uncertain_queue_outcome_keeps_receipt_absent_and_later_views_unattempted():
    prepared = dict(state="WEBTRIS_THREE_GRAPH_VIEWS_PREPARED_NOT_SUBMITTED", snapshot=control.SNAPSHOT,
        outputs=control.OUTPUTS, shared_dependency_snapshot=control.SHARED, allowed_nodes=list(control.NODES),
        commands={view: control.worker_command(view) for view in control.VIEWS},
        resource_ready_nodes_at_preparation=["node004"])
    with patch.object(control.json, "loads", return_value=prepared), patch.object(Path, "read_text", return_value="synthetic"), \
            patch.object(control, "exact_queue_matches", return_value=[]), patch.object(control, "save") as save, \
            patch.object(control, "KeyObservationSession") as session, \
            patch.object(control.subprocess, "run", side_effect=subprocess.TimeoutExpired("synthetic", 60,
                output=b"uncertain", stderr=b"")) as cli:
        with pytest.raises(RuntimeError, match="outcome uncertain"):
            control.submit_prepared()
    assert cli.call_count == 1
    labels = [call.args[0] for call in save.call_args_list]
    assert labels == ["submission_phase_intent", "submission_full_training_intent", "submission_full_training_result"]
    assert save.call_args.args[1]["uncertain"] is True
    environment = cli.call_args.kwargs["env"]
    assert environment["SCHEDULEURM_STATE_DIR"] == str(control.STATE)
    assert environment["SCHEDULEURM_NODES_FILE"] == str(control.STATE / "nodes.json")
    session.assert_not_called()
