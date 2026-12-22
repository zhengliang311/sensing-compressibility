"""First synthetic tests of the new source join and coordinate consumer only."""
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np
import scipy.sparse as sp

SOURCE = Path(__file__).resolve().parents[1] / "scripts/revision/stage1b_source_bound_train_only_guidance_20261020_r2.py"
SPEC = importlib.util.spec_from_file_location(SOURCE.stem, SOURCE)
worker = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = worker
SPEC.loader.exec_module(worker)


class SourceBoundGuidanceTests(unittest.TestCase):
    def fixture(self, case):
        spec = worker.definition(case)
        spec.update(N=5, K_op=2, deployable_capacity=5)
        spec["arrays"]["basis_columns"] = [0, 2]
        item = worker.CASES[case]
        width = np.dtype(item["dtype"]).itemsize // 4
        ids = (np.asarray([str(index).zfill(width) for index in range(1, 6)], dtype=item["dtype"])
               if item["dtype"].startswith("<U") else np.arange(100, 105, dtype=np.int64))
        arrays = spec["arrays"]
        order = np.asarray([1, 0, 2, 3, 4], dtype=np.int64)
        values = dict(physical_node_ids=ids, boundary_node_ids=ids, full_node_basis=np.eye(5), complete_ranking=order,
                      ranked_physical_node_ids=ids[order], analysis_center=np.full(5, 0.25, dtype=np.float64))
        payload = {str(Path(arrays[key])): value for key, value in values.items()}
        for key, name in spec["preprocessing"]["fitted_parameter_files"].items():
            payload[str(Path(name))] = np.full(5, 2.0 if key == "scale" else 10.0, dtype=np.float64)
        graph = dict(schema=item["graph_schema"], scheduler_task_id=item["graph_task"], scale_id=item["scale_id"],
            view="full_training", state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY",
            source_view=str(Path(spec["source_records"]["boundary"]).parent).replace("\\", "/"),
            held_block_read=False, validation_or_future_read=False, summary=dict(physical_node_count=5, K_op=2))
        boundary = dict(scale_id=item["scale_id"], summary=dict(name="full_training"), source_unit=item["source_unit"])
        ranking = dict(schema=worker.RANKING_NAME, scheduler_task_id=item["ranking_task"], original_graph_task=item["graph_task"],
            case=case, scale_id=item["scale_id"], view="full_training", state="FULL_TRAINING_COMPLETE_ROW_RANKING_PUBLISHED_ONLY",
            original_graph_complete=spec["source_records"]["graph"], original_boundary_manifest=spec["source_records"]["boundary"],
            summary=dict(N=5, K_op=2))
        records = {str(Path(spec["source_records"][key])): value for key, value in (("graph", graph), ("boundary", boundary), ("ranking", ranking))}
        records["guidance.json"] = spec
        return spec, payload, records

    def loaded(self, spec, payload, records, path=None):
        with patch.object(worker, "_json", side_effect=lambda name: records[str(Path(name))]), \
                patch.object(np, "load", side_effect=lambda name, **kwargs: payload[str(Path(name))]), \
                patch.object(sp, "load_npz", return_value=sp.eye(5, format="csr", dtype=np.float64)):
            return worker.load_guidance(spec if path is None else path, expected_definition=spec)

    def test_unicode_physical_axis_and_both_numerical_consumers_without_new_math(self):
        spec, payload, records = self.fixture("eea_l0")
        with patch.object(np.linalg, "eigh", side_effect=AssertionError("no new eigensolve")), patch.object(np.linalg, "svd", side_effect=AssertionError("no new ranking")):
            guidance = self.loaded(spec, payload, records)
        self.assertEqual(str(guidance.physical_node_ids.dtype), "<U7")
        self.assertEqual(guidance.physical_node_ids[0], "0000001")
        self.assertEqual(guidance.row_ids.dtype, np.dtype("int64"))
        for values in (guidance.graph_signal_guidance(), guidance.sample_lmmse_guidance()):
            self.assertIs(values["low_frequency_basis"], guidance.low_frequency_basis)
            self.assertIs(values["complete_ranking"], guidance.complete_ranking)
            np.testing.assert_array_equal(values["node_ids"], np.arange(5))
        self.assertEqual(guidance.low_frequency_basis.shape, (5, 2))

    def test_pems_inverse_z_and_tamu_no_second_boundary_center(self):
        for case, expected in (("pems_l0", 11.75), ("tamu_load", 0.75)):
            with self.subTest(case=case):
                spec, payload, records = self.fixture(case)
                guidance = self.loaded(spec, payload, records)
                np.testing.assert_allclose(guidance.centered_graph_input(np.ones((2, 5))), expected)
                self.assertEqual(guidance.manifest["source_unit"], worker.CASES[case]["source_unit"])

    def test_published_json_loader_and_wrong_original_axis_rejected(self):
        spec, payload, records = self.fixture("webtris_l0")
        loaded = self.loaded(spec, payload, records, path="guidance.json")
        self.assertEqual(loaded.manifest["preprocessing"]["boundary_to_graph"], "identity")
        payload[str(Path(spec["arrays"]["boundary_node_ids"]))] = loaded.physical_node_ids[::-1]
        with self.assertRaisesRegex(ValueError, "source axis"):
            self.loaded(spec, payload, records)


if __name__ == "__main__":
    unittest.main()
