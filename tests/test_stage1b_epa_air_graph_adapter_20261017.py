"""New EPA graph contracts on synthetic fitting blocks only."""
import json
from contextlib import contextmanager
from pathlib import Path
import sys
import unittest
import uuid
from unittest.mock import patch

import numpy as np
import scipy.sparse as sp

from scripts.revision import stage1b_epa_air_graph_adapter_20261017 as adapter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import run_stage1b_epa_air_training_graph_20261017 as worker


def fixture(rows, start="2018-01-01T00"):
    rng = np.random.default_rng(181017)
    signal = rng.normal(size=(rows, 4)).astype(np.float64)
    ticks = np.datetime64(start, "us").astype(np.int64) + np.arange(rows, dtype=np.int64) * 3600000000
    coordinates = np.asarray([[34, -118], [35, -119], [36, -120], [37, -121]], dtype=np.float64)
    return signal, ticks, coordinates, np.asarray(["06-001-0001", "06-001-0002", "06-001-0003", "06-001-0004"])


@contextmanager
def synthetic_directory(prefix):
    # Windows tempfile's 0700 directory is inaccessible in this local runner.
    # Use a new ordinary workspace directory; retain its small synthetic evidence.
    directory = Path(__file__).resolve().parents[1] / "logs" / (prefix + uuid.uuid4().hex)
    directory.mkdir()
    yield str(directory)


class NewEPAGraphTests(unittest.TestCase):
    def test_new_node_summary_is_json_publishable_without_new_identity_conventions(self):
        signal = np.random.default_rng(181018).normal(size=(24, 3)).astype(np.float64)
        adjacency = sp.csr_matrix(np.ones((3, 3)) - np.eye(3))
        layers = {name: adjacency for name in ("W_dist", "W_corr", "W_mi", "W_gran")}
        layers["W_layer5"] = [adjacency]
        operator, arrays, summary = adapter.construct_node_structure(layers, signal)
        encoded = json.dumps(summary, sort_keys=True, allow_nan=False)
        self.assertIn("training_structure_only", encoded)
        self.assertEqual(operator.shape, (3, 3))
        self.assertEqual(arrays["node_basis.npy"].shape, (3, 3))

    def test_mi_sample_is_explicit_and_does_not_define_time_lags(self):
        selected = adapter.mi_row_indices(35064)
        self.assertEqual(len(selected), 20000)
        self.assertEqual((selected[0], selected[-1]), (0, 35063))
        self.assertTrue(np.all(np.diff(selected) > 0))
        self.assertEqual(adapter.POLICY["L4"]["rows"], "all_continuous_hourly_fitting_rows_no_linspace")

    def test_irregular_hourly_axis_and_future_rows_are_rejected(self):
        signal, ticks, coords, ids = fixture(400)
        ticks[100] += 3600000000
        with self.assertRaisesRegex(ValueError, "continuous hourly"):
            adapter.validate_training_axes(signal, ticks, coords, ids)
        signal, ticks, coords, ids = fixture(400, "2022-01-01T00")
        with self.assertRaisesRegex(ValueError, "validation or future"):
            adapter.validate_training_axes(signal, ticks, coords, ids)

    def test_air_pearson_excludes_negative_correlation(self):
        x = np.arange(100, dtype=np.float64)
        signal = np.column_stack((x, -x, x * 2, np.cos(x)))
        matrix = adapter.correlation_pearson(signal, k=8, keep_negative=False)
        self.assertEqual(matrix[0, 1], 0)
        self.assertGreater(matrix[0, 2], 0.99)

    def test_monthly_slices_use_actual_calendar_and_minimum_hours(self):
        _, ticks, _, _ = fixture(744 + 672 + 216)
        self.assertEqual(adapter.monthly_slice_labels(ticks), ["2018-01", "2018-02"])

    def test_build_routes_only_mi_through_sample_and_keeps_granger_hourly(self):
        signal, ticks, coords, ids = fixture(21000)
        seen = {}
        def mi(values, **kwargs):
            seen["mi"] = (len(values), kwargs)
            return adapter.correlation_pearson(values, k=8, keep_negative=False)
        def granger(values, **kwargs):
            seen["granger"] = (len(values), kwargs)
            return adapter.correlation_pearson(values, k=8, keep_negative=False)
        with synthetic_directory("synthetic_epa_new_graph_") as directory:
            with patch.object(adapter.estimators, "checkpointed_screened_mutual_information", mi), \
                    patch.object(adapter.estimators, "checkpointed_screened_granger", granger):
                result = adapter.build_training_graph(signal, ticks, coords, ids,
                                                     workspace=Path(directory), jobs=1)
        self.assertEqual((seen["mi"][0], seen["granger"][0]), (20000, 21000))
        self.assertEqual(seen["mi"][1]["pearson_screen_k"], 48)
        self.assertEqual(seen["mi"][1]["k_neighbors"], 5)
        self.assertEqual(seen["granger"][1]["pearson_screen_k"], 32)
        self.assertEqual(seen["granger"][1]["max_lag"], 3)
        self.assertEqual(seen["granger"][1]["alpha"], 0.05)
        self.assertTrue(result.summary["complete_spectrum"])
        self.assertFalse(result.summary["held_block_read"])
        self.assertFalse(result.summary["validation_or_future_read"])

    def test_real_small_air_estimators_and_complete_node_operator(self):
        signal, ticks, coords, ids = fixture(744)
        with synthetic_directory("synthetic_epa_new_graph_real_") as directory:
            result = adapter.build_training_graph(signal, ticks, coords, ids,
                                                 workspace=Path(directory), jobs=1)
        self.assertEqual(set(result.layers), {"W_dist", "W_corr", "W_mi", "W_gran", "W_layer5"})
        self.assertEqual(result.summary["monthly_slice_labels"], ["2018-01"])
        self.assertEqual(result.node_arrays["node_basis.npy"].shape, (4, 4))
        self.assertTrue(np.isfinite(result.operator.data).all())
        self.assertLess(result.summary["maximum_eigenpair_residual"], 1.0e-8)
        self.assertAlmostEqual(float(result.node_arrays["training_modal_energy.npy"].sum()),
                               result.summary["training_energy_total"], places=9)

    def test_file_adapter_loads_only_fitting_arrays_and_preserves_raw_mask_reference(self):
        signal, ticks, coords, ids = fixture(400)
        arrays = {"train_model_input_z.npy": signal, "train_timestamps_us.npy": ticks,
                  "coordinates_lat_lon.npy": coords, "node_ids.npy": ids,
                  "train_observed.npy": np.ones(signal.shape, dtype=np.bool_)}
        manifest = {"schema": "stage1b_epa_california_calendar_boundary_20261017_r1",
                    "scale_id": "epa_hourly_pm25_california_L0", "source_unit": "Micrograms/cubic meter (LC)",
                    "summary": {"name": "synthetic", "train_rows": 400, "retained_stations": 4},
                    "artifacts": {name: {"shape": list(value.shape), "dtype": str(value.dtype)}
                                  for name, value in arrays.items()}}
        with synthetic_directory("synthetic_epa_new_file_") as directory:
            source = Path(directory)
            (source / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            for name, value in arrays.items():
                np.save(source / name, value, allow_pickle=False)
            opened = []
            original_load = np.load
            def observe(path, **kwargs):
                opened.append(Path(path).name)
                return original_load(path, **kwargs)
            with patch.object(worker, "VIEWS", {"synthetic": (400, 4)}), patch.object(np, "load", observe):
                loaded, recorded = worker.read_fitting_arrays(source, "synthetic", np)
            self.assertEqual(set(opened), set(arrays))
            self.assertEqual(loaded["train_observed.npy"].dtype, np.bool_)
            self.assertEqual(recorded["source_unit"], "Micrograms/cubic meter (LC)")


if __name__ == "__main__":
    unittest.main()
