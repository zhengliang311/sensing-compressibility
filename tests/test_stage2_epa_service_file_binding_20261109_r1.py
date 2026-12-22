"""FIRST new file-binding contracts, synthetic values/mocked reads only."""
from contextlib import ExitStack, contextmanager
from pathlib import PurePosixPath
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
import scipy.sparse as sp

from scripts.revision import stage2_epa_88101_service_file_binding_20261109_r1 as target


def synthetic_case():
    case = "L1__full_training"
    n, k = target.training.CASES[case]["N"], target.training.CASES[case]["K"]
    ids = np.array(["01-001-%04d" % i for i in range(n)], dtype="U11")
    rows = np.arange(n, dtype=np.int64)
    ranking = rows[::-1].copy()
    ticks = target.service.START_US + np.arange(8760, dtype=np.int64) * target.service.HOUR_US
    mask = np.zeros((8760, n), dtype=bool)
    mask.flat[:target.transfer.CASES[case]["observed_count"]] = True
    arrays = dict(input_ids=ids, graph_ids=ids.copy(), boundary_ids=ids.copy(),
        fit_ids=ids.copy(), row_indices=rows, ranking=ranking, ranked_ids=ids[ranking],
        timestamps=ticks, full_basis=np.eye(n), center=np.full(n, 3.),
        scale=np.ones(n), mean_z=np.zeros(n), covariance=np.eye(n),
        validation_z=np.arange(8760*n, dtype=np.float64).reshape(8760, n) / 1000,
        raw_observed=mask)
    operator = sp.eye(n, format="csr", dtype=np.float64)
    records = {role: {} for role in ("input_complete", "input_manifest",
        "graph_complete", "guidance_complete", "boundary_manifest", "boundary_complete",
        "accepted_ID_metadata", "accepted_fit_metadata")}
    records["graph_complete"]["artifacts"] = {"normalized_node_operator.npz":
        dict(format="scipy_csr_npz", shape=[n, n], dtype="float64", nnz=n)}
    records["boundary_manifest"]["artifacts"] = {}
    records["accepted_fit_metadata"]["arrays"] = {}
    own = {"artifacts": {"validation_pm25.npy": dict(shape=[8760, n], dtype="float64")}}
    axes = dict(physical_node_ids=ids, row_indices=rows, complete_ranking_rows=ranking)
    binding = SimpleNamespace(case=case, physical_ids=ids, node_ids=rows, K_op=k,
        axes=axes, complete_ranking=ranking)
    return case, arrays, records, own, operator, binding


@contextmanager
def mocked_loading(arrays, records, own, operator, binding):
    events = []
    def read_json(sources, role):
        events.append("json:" + role)
        return records[role]
    def read_array(sources, role, artifacts, filename, shape, dtype):
        events.append("array:" + role)
        value = arrays[role]
        assert value.shape == shape and value.dtype == np.dtype(dtype)
        return value
    def validated(*args):
        events.append("accepted_metadata")
        return own, {}
    with ExitStack() as stack:
        stack.enter_context(patch.object(target, "_compute_node"))
        stack.enter_context(patch.object(target, "_json", side_effect=read_json))
        stack.enter_context(patch.object(target, "_array", side_effect=read_array))
        stack.enter_context(patch.object(target, "_path", side_effect=lambda sources, role: role))
        np_load = stack.enter_context(patch.object(target.np, "load",
            side_effect=lambda role, **kw: arrays[role]))
        stack.enter_context(patch.object(target.sp, "load_npz", return_value=operator))
        metadata = stack.enter_context(patch.object(target.transfer, "validate_records", side_effect=validated))
        train_metadata = stack.enter_context(patch.object(target.training, "bind_metadata"))
        bind = stack.enter_context(patch.object(target.service, "bind_training_assets", return_value=binding))
        yield events, np_load, metadata, train_metadata, bind


class FirstEPAServiceFileBinding(unittest.TestCase):
    def test_first_source_map_uses_raw_producer_file_and_saved_assets_only(self):
        for case in ("L1__full_training", "L2__full_training"):
            with self.subTest(case=case):
                sources = target.source_inputs(case)
                own = PurePosixPath(target.transfer.specification(case)["input"])
                self.assertEqual(sources["raw_truth"]["path"], str(own / "validation_pm25.npy"))
                self.assertEqual(sources["raw_truth"]["read_phase"], "downstream_scoring")
                self.assertEqual(sources["validation_z"]["path"], str(own / "validation_model_coordinate_z.npy"))
                self.assertEqual(sources["raw_observed"]["path"], str(own / "validation_observed.npy"))
                self.assertEqual(sources["covariance"]["path"], target.saved.saved_fit_locations(case)["covariance.npy"])
                self.assertEqual(sources["center"]["path"], target.training.source_inputs(case)["center"]["path"])
                self.assertNotIn("analysis_center", sources)
                self.assertNotIn("z", sources)
                self.assertNotIn("mask", sources)
                names = [PurePosixPath(v["path"]).name for v in sources.values()]
                self.assertNotIn("train_model_input_z.npy", names)
                self.assertNotIn("train_observed.npy", names)
                self.assertFalse(any("future" in name for name in names))

    def test_first_loading_joins_existing_metadata_and_axes_without_truth(self):
        case, arrays, records, own, operator, binding = synthetic_case()
        with mocked_loading(arrays, records, own, operator, binding) as (events, loads, metadata, training, bind):
            loaded = target.load_case(case)
            self.assertIs(loaded.binding, binding)
            self.assertIs(loaded.raw_mask, arrays["raw_observed"])
            self.assertIs(loaded.model_input_z, arrays["validation_z"])
            self.assertIs(loaded.raw_truth_record, own["artifacts"])
            self.assertNotIn("array:raw_truth", events)
            self.assertLess(events.index("accepted_metadata"), events.index("array:input_ids"))
            self.assertEqual([c.args[0] for c in loads.call_args_list], ["ranking", "ranked_ids"])
            self.assertTrue(all(c.kwargs == dict(mmap_mode="r", allow_pickle=False) for c in loads.call_args_list))
            metadata.assert_called_once_with(case, records["input_complete"], records["input_manifest"],
                records["graph_complete"], records["guidance_complete"])
            training.assert_called_once_with(case, records["boundary_manifest"], records["boundary_complete"],
                records["graph_complete"], records["accepted_fit_metadata"])
            self.assertEqual(bind.call_args.kwargs["low_frequency_basis"].shape,
                (len(binding.node_ids), binding.K_op))
        # This invokes the existing axis validator through the NEW loading call,
        # not a solver, eigendecomposition, fitting or old test suite.
        arrays["timestamps"] = arrays["timestamps"].copy()
        arrays["timestamps"][20] += target.service.HOUR_US
        with mocked_loading(arrays, records, own, operator, binding) as (events, _, _, _, bind):
            with self.assertRaisesRegex(RuntimeError, "calendar differs"):
                target.load_case(case)
            bind.assert_not_called()
            self.assertNotIn("array:raw_truth", events)

    def test_first_coordinate_gives_decoder_only_prefix_then_opens_truth_for_scorer(self):
        case, arrays, _, own, _, binding = synthetic_case()
        loaded = target.EPAFileInputs(case, binding, target.source_inputs(case), own["artifacts"],
            arrays["input_ids"], arrays["timestamps"], arrays["validation_z"], arrays["raw_observed"])
        events = []
        result, prediction = {"status": "synthetic_score_only"}, object()
        truth = np.where(loaded.raw_mask, loaded.model_input_z, np.nan)
        prefix = binding.complete_ranking[:2]
        def predict(context, retained, *, method):
            events.append("predict")
            self.assertIs(context, binding)
            self.assertEqual(method, "sample_lmmse")
            np.testing.assert_array_equal(retained.budget.selected_model_input_z, loaded.model_input_z[:, prefix])
            np.testing.assert_array_equal(retained.budget.selected_observation_mask, loaded.raw_mask[:, prefix])
            self.assertEqual(retained.budget.selected_model_input_z.shape, (8760, 2))
            self.assertFalse(hasattr(retained, "raw_truth_pm25"))
            return prediction
        def read_truth(sources, role, record, filename, shape, dtype):
            self.assertEqual(events, ["predict"])
            self.assertEqual((role, filename, shape, dtype),
                ("raw_truth", "validation_pm25.npy", truth.shape, "float64"))
            self.assertIs(record, own["artifacts"])
            events.append("raw_truth")
            return truth
        def score(context, predicted, **kwargs):
            self.assertEqual(events, ["predict", "raw_truth"])
            self.assertIs(predicted, prediction)
            self.assertIs(kwargs["raw_truth_pm25"], truth)
            self.assertIs(kwargs["raw_mask"], loaded.raw_mask)
            self.assertIs(kwargs["physical_ids"], loaded.physical_ids)
            self.assertIs(kwargs["timestamps_us"], loaded.timestamps_us)
            events.append("score")
            return result
        with patch.object(target, "_compute_node"), \
                patch.object(target.service, "predict_retained", side_effect=predict), \
                patch.object(target, "_array", side_effect=read_truth), \
                patch.object(target.service, "score_complete_validation", side_effect=score):
            self.assertIs(target.evaluate_coordinate(loaded, method="sample_lmmse", sensor_budget=2), result)
        self.assertEqual(events, ["predict", "raw_truth", "score"])

    def test_first_array_binding_rejects_wrong_raw_declaration_before_scoring(self):
        value = np.zeros((24, 2), dtype=np.float64)
        record = {"validation_pm25.npy": dict(shape=[24, 2], dtype="float64")}
        with patch.object(target, "_path", return_value="synthetic_path"), \
                patch.object(target.np, "load", return_value=value) as load:
            self.assertIs(target._array({}, "raw_truth", record, "validation_pm25.npy", (24, 2), "float64"), value)
            load.assert_called_once_with("synthetic_path", mmap_mode="r", allow_pickle=False)
            with self.assertRaisesRegex(ValueError, "artifact declaration/axis differs"):
                target._array({}, "raw_truth", {"validation_model_coordinate_z.npy": record["validation_pm25.npy"]},
                    "validation_pm25.npy", (24, 2), "float64")


if __name__ == "__main__":
    unittest.main(verbosity=2)
