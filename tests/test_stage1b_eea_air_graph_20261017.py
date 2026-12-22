"""Only the new EEA binding/publication contracts; no accepted arrays or science."""
import io
import json
from pathlib import Path
import sys
import types
import unittest
import uuid
from unittest.mock import Mock, mock_open, patch

import numpy as np
import scipy.sparse as sp

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import stage1b_eea_air_graph_inputs_20261017 as inputs
import run_stage1b_eea_air_training_graph_20261017 as worker


class NewEEABindingTests(unittest.TestCase):
    def binding(self):
        rows, nodes = inputs.VIEWS["train2018_hold2019"]
        shapes = ((rows, nodes), (rows,), (nodes, 2), (nodes,), (rows, nodes))
        dtypes = (np.dtype("float64"), np.dtype("int64"), np.dtype("float64"), np.dtype("U9"), np.dtype("bool"))
        arrays = {name: types.SimpleNamespace(shape=shape, dtype=dtype)
                  for name, shape, dtype in zip(inputs.INPUT_NAMES, shapes, dtypes)}
        manifest = dict(schema=inputs.BOUNDARY_SCHEMA, scale_id=inputs.SCALE_ID, source_unit="ug/m3",
            summary=dict(name="train2018_hold2019", train_rows=rows, retained_stations=nodes),
            artifacts={name: dict(shape=list(value.shape), dtype=str(value.dtype)) for name, value in arrays.items()})
        return arrays, manifest

    def test_explicit_eea_axes_and_unit_load_only_the_five_training_members(self):
        arrays, manifest = self.binding()
        loader = Mock(side_effect=lambda path, **kwargs: arrays[Path(path).name])
        synthetic_np = types.SimpleNamespace(load=loader, bool_=np.bool_)
        with patch.object(Path, "open", mock_open(read_data=json.dumps(manifest))):
            loaded, recorded = inputs.read_fitting_arrays(Path("synthetic_eea"), "train2018_hold2019", synthetic_np)
        self.assertEqual(set(loaded), set(inputs.INPUT_NAMES))
        self.assertEqual({Path(call.args[0]).name for call in loader.call_args_list}, set(inputs.INPUT_NAMES))
        self.assertTrue(all(call.kwargs == dict(mmap_mode="r", allow_pickle=False) for call in loader.call_args_list))
        self.assertEqual(recorded["source_unit"], "ug/m3")
        self.assertEqual([value[1] for value in inputs.VIEWS.values()], [146, 149, 147, 144])

    def test_epa_unit_or_schema_cannot_silently_enter_eea_binding(self):
        for key, wrong in (("source_unit", "Micrograms/cubic meter (LC)"),
                           ("schema", "stage1b_epa_california_calendar_boundary_20261017_r1")):
            arrays, manifest = self.binding()
            manifest[key] = wrong
            loader = Mock()
            with patch.object(Path, "open", mock_open(read_data=json.dumps(manifest))):
                with self.assertRaisesRegex(RuntimeError, "EEA fitting view/schema/physical axis/unit"):
                    inputs.read_fitting_arrays(Path("synthetic_eea"), "train2018_hold2019",
                                              types.SimpleNamespace(load=loader, bool_=np.bool_))
            loader.assert_not_called()

    def test_shared_air_math_is_directly_reused_and_new_policy_is_explicit(self):
        self.assertIs(inputs.build_training_graph, inputs.air_math.build_training_graph)
        self.assertIs(inputs.POLICY, inputs.air_math.POLICY)
        self.assertEqual(inputs.POLICY_BINDING["new_EEA_policy"],
            dict(sigma_km=300.0, MI_screen=48, Granger_screen=32, monthly_minimum_hours=336))
        self.assertFalse(inputs.POLICY_BINDING["old_EEA_graph_reproduction_claimed"])
        self.assertEqual(inputs.POLICY_BINDING["old_EEA_builder_declared_defaults"]["sigma_km"], 50.0)

    def test_new_eea_publication_preserves_unit_and_policy_without_running_graph_math(self):
        directory = Path(__file__).resolve().parents[1] / "logs" / ("synthetic_eea_graph_publish_" + uuid.uuid4().hex)
        directory.mkdir()
        adjacency = sp.csr_matrix(np.ones((3, 3)) - np.eye(3))
        layers = {name: adjacency for name in ("W_dist", "W_corr", "W_mi", "W_gran")}
        layers["W_layer5"] = [adjacency]
        result = types.SimpleNamespace(layers=layers, operator=sp.eye(3, format="csr"),
            node_arrays={"eigenvalues.npy": np.arange(3, dtype=np.float64)},
            summary=dict(monthly_slice_labels=["2018-01"], physical_node_count=3))
        arrays = {"node_ids.npy": np.asarray(["DE-A", "DE-B", "DE-C"]),
                  "coordinates_lat_lon.npy": np.asarray([[50., 9.], [51., 10.], [52., 11.]])}
        report = worker.publish(directory, Path("synthetic_eea_source"), "synthetic", arrays,
            {"source_unit": "ug/m3"}, result, inputs, np, sp, {}, {})
        self.assertEqual(report["schema"], inputs.SCHEMA)
        self.assertEqual(report["scale_id"], "eea_hourly_pm25_germany_L0")
        self.assertEqual(report["source_unit"], "ug/m3")
        self.assertEqual(report["graph_policy_binding"], inputs.POLICY_BINDING)
        self.assertFalse(report["held_block_read"])
        self.assertFalse(report["validation_or_future_read"])
        self.assertFalse(report["scientific_acceptance"])
        self.assertTrue((directory / "complete.json").is_file())


if __name__ == "__main__":
    unittest.main()
