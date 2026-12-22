"""FIRST native-cache type metadata and once-only two-input contracts; RAM only."""
import io
import json
from pathlib import Path, PurePosixPath
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LOCAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOCAL / "scripts/revision"))
import inspect_tamu_native_cache_contract_20261028_r1 as worker
import prepare_submit_tamu_native_cache_contract_once_20261028_r1 as dispatch


class FirstNativeCacheContracts(unittest.TestCase):
    def test_original_dense_axes_na_and_ordered_csr_are_described_without_values_or_coercion(self):
        import numpy as np
        import pandas as pd
        import scipy.sparse as sparse
        item = dict(key="toy", cache="original-toy", bytes=1, N=3, T=2, signal="load_mw")
        X = np.arange(6, dtype=np.float64).reshape(2, 3); before = X.copy()
        coords = pd.DataFrame({"BUS_AREA": pd.array(["A", None, "C"], dtype=pd.StringDtype(storage="python", na_value=float("nan"))),
            "BASE_KV": np.array([230, 115, 230], dtype=np.float64), "ZONE": pd.array(["a", None, "c"], dtype=pd.StringDtype(storage="python", na_value=pd.NA))}, index=pd.Index([11, 12, 13], name="BUS_I"))
        graph = sparse.csr_matrix(np.array([[0, 1, 0], [1, 0, 2], [0, 2, 0]], dtype=np.float64))
        dates = pd.date_range("2016-01-01", periods=2, freq="h")
        cache = dict(X=X, X_raw=X.copy(), total_load_mw=np.array([3, 4], dtype=np.float64), coords=coords, dates=dates,
            meta=dict(system="tamu", N=3, T=2, signal="load_mw", year=2016, time_window="full_year"),
            W_road=graph, W_dist=graph, W_corr=graph.copy(), W_mi=graph.copy(), W_gran=graph.copy(), W_layer5=[graph.copy(), graph.copy()])
        report = worker.cache_metadata(cache, item, np, pd, sparse)
        self.assertEqual(report["dense"]["X"]["shape"], [2, 3])
        self.assertEqual([row["name"] for row in report["axes"]["columns"]], ["BUS_AREA", "BASE_KV", "ZONE"])
        self.assertEqual(report["axes"]["columns"][0]["missing_sentinel"], "NaN")
        self.assertEqual(report["axes"]["columns"][2]["missing_sentinel"], "pd.NA")
        self.assertEqual(report["axes"]["columns"][0]["missing_count"], 1)
        self.assertEqual(report["axes"]["dates_dtype"], str(dates.dtype))
        self.assertEqual([row["index"] for row in report["ordered_l5_slices"]], [0, 1])
        self.assertTrue(report["road_dist_same_object"])
        self.assertFalse(report["raw_numeric_values_scanned"])
        self.assertFalse(report["axis_values_or_meta_values_returned"])
        self.assertNotIn('"load_mw"', json.dumps(report))
        np.testing.assert_array_equal(X, before)
        self.assertIs(cache["W_road"], graph)

    def test_each_original_loaded_once_in_order_and_first_failure_stops_peer(self):
        cases = [dict(key="a", cache="source-a", bytes=8), dict(key="b", cache="source-b", bytes=8)]
        calls, publications = [], []
        class MemoryPath:
            def __init__(self, path): self.path = path
            def stat(self): return SimpleNamespace(st_size=8)
            def open(self, mode): return io.BytesIO(self.path.encode())
        def loader(stream): calls.append(stream.read().decode()); return {}
        metadata = lambda cache, item, *modules: dict(case=item["key"])
        with patch.object(worker, "Path", MemoryPath), patch.object(worker, "write", side_effect=lambda name, value: publications.append((name, value))):
            result = worker.inspect_cases(cases, loader, None, None, None, metadata=metadata)
        self.assertEqual(calls, ["source-a", "source-b"])
        self.assertEqual(result, [dict(case="a"), dict(case="b")])
        self.assertEqual([name for name, value in publications], ["a.metadata.json", "b.metadata.json"])
        calls.clear(); publications.clear()
        def failed(stream): calls.append(stream.read().decode()); raise ValueError("synthetic native incompatibility")
        with patch.object(worker, "Path", MemoryPath), patch.object(worker, "write", side_effect=lambda name, value: publications.append((name, value))):
            with self.assertRaisesRegex(RuntimeError, "failed for a"):
                worker.inspect_cases(cases, failed, None, None, None, metadata=metadata)
        self.assertEqual(calls, ["source-a"])
        self.assertEqual(publications, [])

    def test_actual_reader_acceptances_and_real_worker_name_bind_one_small_task(self):
        self.assertEqual(Path(worker.__file__).name, worker.WORKER_NAME)
        self.assertEqual(PurePosixPath(dispatch.SOURCE).name, worker.WORKER_NAME)
        config = dispatch.definition()
        self.assertEqual([row["key"] for row in config["cases"]], ["tamu_load", "tamu_v2k"])
        task = dispatch.description()
        self.assertEqual((task["cpu"], task["ram_mib"], task["allowed_nodes"], task["result_sync"]), (1, 8192, ["node002"], False))
        self.assertIn(dispatch.PYTHON + " -I -B ", task["command"])
        self.assertTrue(task["command"].startswith("timeout 600s "))
        self.assertEqual(task["argv"][task["argv"].index("--max-auto-retry") + 1], "0")
        self.assertNotIn("scomp-py310/bin/python", task["command"])


if __name__ == "__main__": unittest.main()
