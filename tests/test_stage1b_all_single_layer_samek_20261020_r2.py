"""First new small interface cases; no accepted scientific assets are loaded."""
import contextlib
import io
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
import scipy.sparse as sp

from scripts.revision import stage1b_all_single_layer_samek_20261020_r2 as worker
from scripts.revision import stage1b_fixed_basis_paired_controls_20261018 as controls
from scripts.revision import stage1b_pems_tamu_matched_controls_20261020_r1 as pems_helper
from scripts.revision import stage2_actionable_node_bandwidth as node_math


def config():
    return json.loads((Path(__file__).resolve().parents[1] / "configs" / (worker.NAME + ".json")).read_text())


def example():
    signal = np.arange(1., 17.).reshape(4, 4)
    denominator = float(np.sum(signal * signal))
    primary = dict(held_operational_input_energy=denominator, captured_fraction_at_fixed_K=.8)
    adjacency = sp.csr_matrix(np.ones((4, 4)) - np.eye(4))
    physical = controls.physical_control(signal, adjacency.toarray(), 2, denominator, .8)
    old = dict(accepted_full_held_denominator=denominator, accepted_main_fraction=.8, physical=physical)
    return signal, primary, adjacency, old


class FirstSingleLayerInterfaces(unittest.TestCase):
    def test_fixed_eleven_folds_and_layer_coordinates_no_extra_inner_L5(self):
        frozen = config()
        items = [worker.case_definition(frozen, case) for case in frozen["cases"]]
        self.assertEqual(len(items), 11)
        self.assertEqual(sum(len(item["layers"]) for item in items), 54)
        self.assertEqual(sum(len(item["layers"]) - int(item["reused_layer"] is not None) for item in items), 45)
        self.assertEqual(sum(item["panel"].startswith("old_eight") for item in items), 8)
        self.assertNotIn("W_layer5", worker.case_definition(frozen, "pems_l0")["layers"])
        for case in ("webtris_train2w_hold2w", "webtris_train4w_hold2w"):
            self.assertIsNone(worker.case_definition(frozen, case)["reused_layer"])
            self.assertIn("W_road", worker.case_definition(frozen, case)["layers"])

    def test_stable_reduction_matches_original_on_new_synthetic_slices_without_production_hash(self):
        slices = [sp.csr_matrix(np.array([[0., 1., 0.], [1., 0., 2.], [0., 2., 0.]])),
                  sp.csr_matrix(np.array([[0., 3., 4.], [3., 0., 0.], [4., 0., 0.]]))]
        reference, _ = node_math._collapse_layer5_adjacencies(slices, mode="stable", symmetry_tolerance=1e-11)
        with patch.object(node_math, "sparse_matrix_sha256", side_effect=AssertionError("new old-asset hash")):
            actual = worker.stable_adjacency(slices, node_math=node_math, sp=sp)
        np.testing.assert_array_equal(actual.toarray(), reference.toarray())

    def test_reuse_old_physical_new_single_degenerate_K_keeps_bounds_and_no_random(self):
        signal, primary, adjacency, old = example()
        item = dict(N=4, K=2, rows=4, family="epa", layers=["W_dist", "W_corr"], reused_layer="W_dist")
        with patch.object(controls, "physical_control", wraps=controls.physical_control) as solve, \
                patch.object(controls, "random_controls", side_effect=AssertionError("old random recomputed")):
            result = worker.score_all(signal, item=item, primary=primary, old_control=old,
                adjacencies={"W_corr": adjacency}, controls=controls, np=np)
        self.assertEqual(solve.call_count, 1)
        self.assertFalse(result["single_layers"]["W_dist"]["recomputed"])
        report = result["single_layers"]["W_corr"]["result"]
        self.assertEqual(report["exact_rank_K_status"], "not_identified")
        self.assertIsNone(report["captured_fraction_at_fixed_K"])
        self.assertEqual((report["lower_complete_block_rank"], report["upper_complete_block_rank"]), (1, 4))
        self.assertEqual(report["fixed_K"], 2)
        self.assertIn("delta_multilayer_minus_single_bounds", report)
        self.assertEqual(old["physical"]["normalization"], "D^-1/2(D-W_dist)D^-1/2_isolated_diagonal_zero")

    def test_webtris_old_geographic_proxy_is_not_reused_as_road(self):
        signal, primary, adjacency, old = example()
        layers = ["W_road", "W_corr", "W_mi", "W_gran", "W_layer5"]
        item = dict(N=4, K=2, rows=4, family="webtris", layers=layers, reused_layer=None)
        with patch.object(controls, "physical_control", wraps=controls.physical_control) as solve:
            result = worker.score_all(signal, item=item, primary=primary, old_control=old,
                adjacencies={name: adjacency for name in layers}, controls=controls, np=np)
        self.assertEqual(solve.call_count, 5)
        self.assertEqual(list(result["single_layers"]), layers)
        self.assertTrue(result["single_layers"]["W_road"]["recomputed"])
        self.assertFalse(result["original_geographic_proxy_reference"]["recomputed"])
        self.assertFalse(result["single_layer_selected_using_held"])

    def test_changed_denominator_stops_before_any_new_solve(self):
        signal, primary, adjacency, old = example()
        primary["held_operational_input_energy"] *= 2
        item = dict(N=4, K=2, rows=4, family="epa", layers=["W_corr"], reused_layer=None)
        with patch.object(controls, "physical_control", side_effect=AssertionError("science before denominator")):
            with self.assertRaisesRegex(ValueError, "denominator"):
                worker.score_all(signal, item=item, primary=primary, old_control=old,
                    adjacencies={"W_corr": adjacency}, controls=controls, np=np)

    def test_saved_temporal_coordinates_and_input_paths_do_not_load_main_basis(self):
        frozen = config()
        janapr = worker.case_definition(frozen, "tamu_janapr")
        self.assertEqual(worker.temporal_files(janapr), [f"W_layer5__2016-{month:02d}.npz" for month in range(1, 5)])
        for case in frozen["cases"]:
            paths = worker.input_paths(frozen, case)
            self.assertFalse(any(path.endswith("node_basis.npy") or path.endswith("eigenvalues.npy") for path in paths))
            self.assertTrue(all("\\" not in path for path in paths))
        with patch.object(worker, "read_inputs", side_effect=AssertionError("default input read")), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(worker.run(["--case", "pems_l0"]), 0)

    def test_pems_and_tamu_read_the_original_input_domain_and_only_one_analysis_center(self):
        for case in ("pems_l0", "tamu_janfeb"):
            with self.subTest(case=case):
                frozen = config()
                frozen["cases"][case].update(N=3, K=1, rows=4)
                item = worker.case_definition(frozen, case)
                source, graph_path, primary_path, control_path, _ = worker.paths_for(frozen, case)
                ids = np.array([101, 202, 303], dtype=np.int64)
                raw = np.arange(12., dtype=np.float64).reshape(4, 3)
                center = np.array([.2, .3, .4])
                mask = np.ones_like(raw, dtype=bool)
                mask[1, 1] = False
                if case == "pems_l0": raw[1, 1] = np.nan
                impute = np.array([.5, .6, .7])
                ticks = np.datetime64(item["held_start"], "us").astype(np.int64) + np.arange(4) * item["step_minutes"] * 60000000
                matrix = sp.csr_matrix(np.ones((3, 3)) - np.eye(3))
                files = [layer + ".npz" for layer in item["layers"] if layer != "W_layer5"] + worker.temporal_files(item)
                graph = dict(schema=item["graph_schema"], scheduler_task_id=item["graph_task"], view=item["view"],
                    source_view=str(source), scale_id=item["scale_id"], source_unit=item["source_unit"],
                    summary=dict(K_op=1, physical_node_count=3,
                        operator_construction=dict(components=[dict(logical_component_names=item["layers"])])),
                    artifacts={name: dict(format="scipy_csr_npz", shape=[3, 3], dtype="float64", nnz=6) for name in files})
                boundary = dict(scale_id=item["scale_id"], summary=dict(name=item["view"]), artifacts={})
                primary = dict(scheduler_task_id=item["primary_task"], original_fitting_graph_task=item["graph_task"],
                    original_graph_complete=str(graph_path / "complete.json"), view=item["view"], physical_nodes=3,
                    fixed_K=1, held_rows=4, source_unit=item["source_unit"], basis_refit=False, K_reselected=False,
                    held_mean_reestimated=False, validation_or_future_read=False, boundary_z_used=False,
                    held_filling="existing_fitting_observed_log1p_median", boundary_training_center_subtracted_again=False,
                    normalization="none_no_log1p_no_standard_deviation_scaling")
                old = dict(scheduler_task_id=item["control_task"], original_graph_task=item["graph_task"],
                    original_primary_task=item["primary_task"], view=item["view"], physical_nodes=3, fixed_K=1, held_rows=4)
                documents = {str(graph_path / "complete.json"): graph, str(source / "manifest.json"): boundary,
                             str(primary_path): primary, str(control_path): old}
                def fake_array(directory, name, declaration, np):
                    return {item["axis"]: ids, item["held"]: raw, "held_training_timestamps_us.npy": ticks,
                            item["center"]: center, "held_training_observed.npy": mask, "fitting_impute_log1p.npy": impute}[name]
                with patch.object(Path, "read_text", lambda path, **kwargs: json.dumps(documents[path.as_posix()])), \
                        patch.object(worker, "array", side_effect=fake_array), patch.object(sp, "load_npz", return_value=matrix):
                    signal, _, _, _ = worker.read_inputs(frozen, case, np=np, sp=sp, node_math=node_math, pems_helper=pems_helper)
                expected = pems_helper.pems_held_log1p(raw, mask, impute, np) if case == "pems_l0" else raw
                np.testing.assert_array_equal(signal, expected - center[None, :])


if __name__ == "__main__":
    unittest.main()
