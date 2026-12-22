"""FIRST small-fixture export, once-only partial retention and actual new binding."""
from contextlib import contextmanager
import io
import json
from pathlib import Path, PurePosixPath
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LOCAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOCAL / "scripts/revision"))
import export_tamu_neutral_cache_20261028_r1 as worker
import prepare_submit_tamu_neutral_export_once_20261028_r1 as dispatch
import tamu_l5_neutral_loader_20261028_r1 as loader


class FirstNeutralExportContracts(unittest.TestCase):
    def test_new_serialization_exactly_preserves_all_numeric_members_and_rejects_an_unmapped_member(self):
        import numpy as np
        import pandas as pd
        import scipy.sparse as sparse
        memory, directories = {}, set()
        numpy_load = np.load
        @contextmanager
        def ram_open(path, mode="r", **kwargs):
            name = str(path)
            if "x" in mode:
                if name in memory: raise FileExistsError(name)
                stream = io.BytesIO() if "b" in mode else io.StringIO()
            else:
                stream = io.BytesIO(memory[name]) if "b" in mode else io.StringIO(memory[name])
            try:
                yield stream
                if "x" in mode: memory[name] = stream.getvalue()
            finally: stream.close()
        def ram_load(path, **kwargs):
            return numpy_load(path if hasattr(path,"read") else io.BytesIO(memory[str(path)]), **kwargs)
        with patch.object(Path,"open",autospec=True,side_effect=ram_open), patch.object(Path,"mkdir",autospec=True,side_effect=lambda path,**kwargs:directories.add(str(path))), patch.object(np,"load",side_effect=ram_load):
            for key, order in (("tamu_load", "F"), ("tamu_v2k", "C")):
                item = dict(key=key, cache="synthetic-only", bytes=1, N=3, T=2, signal="load_mw" if key == "tamu_load" else "voltage_pu", order=order)
                X = np.array([[1., float("nan"), -3.], [2., 7., 0.]], order=order)
                coords = pd.DataFrame({"BUS_AREA":np.array([9,2,8], dtype=np.int64), "BASE_KV":np.array([230.,115.,345.]), "ZONE":np.array([3,1,2], dtype=np.int64)}, index=pd.Index(np.array([31,11,21], dtype=np.int64), name="BUS_I")); coords.columns.name="physical_columns"
                dates = pd.DatetimeIndex(np.array(["2016-01-01T00:00", "2016-01-01T01:00"], dtype="datetime64[us]"), name="GMT", freq="h")
                graph = sparse.csr_matrix((np.array([4.,float("nan"),2.]), np.array([2,0,1],dtype=np.int32), np.array([0,2,2,3],dtype=np.int32)), shape=(3,3))
                meta = dict(system="synthetic", N=3, T=2, signal=item["signal"], year=2016, time_window="fixture")
                if key == "tamu_v2k": meta["noise_rel"] = 0.0007
                cache = dict(X=X, X_raw=X.copy(order=order), total_load_mw=np.array([4.,5.]), coords=coords, dates=dates, meta=meta,
                    W_road=graph, W_dist=graph, W_corr=graph.copy(), W_mi=graph.copy(), W_gran=graph.copy(), W_layer5=[graph.copy() for _ in range(12)])
                target = Path("RAM") / key
                manifest = worker.export_case(cache, item, target, np, pd, sparse)
                restored = loader.assemble(target, manifest, np=np, pandas=pd, sparse=sparse)
                report = worker.compare_roundtrip(cache, restored, np)
                self.assertEqual((report["primitive_arrays_compared"], report["unique_csr_compared"], report["csr_component_arrays_compared"]), (8,16,48))
                self.assertTrue(report["exact"])
                self.assertEqual((str(restored["dates"].dtype), restored["dates"].name, restored["dates"].freqstr, restored["coords"].columns.name), ("datetime64[us]","GMT","h","physical_columns"))
                self.assertIs(restored["W_road"], restored["W_dist"])
                self.assertEqual(list(restored["meta"]), list(meta))
                restored["W_layer5"][7].indices[0] = 1
                with self.assertRaisesRegex(ValueError, "L5_07.indices"): worker.compare_roundtrip(cache, restored, np)
                extra = dict(cache, actual_unmapped_member=1); absent = Path("RAM") / (key + "_must_not_exist")
                with self.assertRaisesRegex(ValueError, "actual_unmapped_member"): worker.export_case(extra, item, absent, np, pd, sparse)
                self.assertNotIn(str(absent),directories)

    def test_peer_failure_keeps_first_complete_and_child_result_is_retained_before_parsing(self):
        root = Path("RAM"); files = [root / "a.pkl", root / "b.pkl"]
        items = [dict(key=key, cache=str(path), bytes=1, N=3, T=2) for key,path in zip(("a","b"),files)]
        publications = []; native = SimpleNamespace(load_case=lambda path: {})
        with patch.object(Path,"stat",return_value=SimpleNamespace(st_size=1)), patch.object(Path,"open",side_effect=lambda *args,**kwargs:io.BytesIO(b"x")), patch.object(worker, "NEUTRAL_ROOT", root), patch.object(worker, "OUTPUT", root), patch.object(worker.pickle, "load", side_effect=[{}, ValueError("peer failure")]) as loads, patch.object(worker, "export_case"), patch.object(worker, "compare_roundtrip", return_value=dict(exact=True)), patch.object(worker, "original_consumer", return_value=dict(returncode=0)) as consumers, patch.object(worker, "write_json", side_effect=lambda path,value: publications.append((path.name,value))):
            with self.assertRaisesRegex(ValueError, "peer failure"): worker.convert_cases(items,native,None,None,None)
        self.assertEqual(loads.call_count, 2); self.assertEqual(consumers.call_count, 1)
        self.assertEqual([name for name,value in publications], ["a.complete.json"])
        publications.clear()
        runner = lambda *args,**kwargs: SimpleNamespace(returncode=0,stdout="not JSON",stderr="")
        with patch.object(worker, "OUTPUT", root), patch.object(worker, "write_json", side_effect=lambda path,value: publications.append((path.name,value))):
            with self.assertRaises(json.JSONDecodeError): worker.original_consumer(root/"a",items[0],loader,runner=runner)
        self.assertEqual(publications, [("a.consumer_result.json",dict(returncode=0,stdout="not JSON",stderr=""))])

    def test_actual_acceptance_and_three_real_members_bind_only_the_new_small_task(self):
        self.assertEqual(Path(worker.__file__).name,worker.WORKER_NAME)
        self.assertEqual(PurePosixPath(dispatch.SOURCE).name,worker.WORKER_NAME)
        config = dispatch.definition(); self.assertEqual(config["native_contract_task_id"],"t21139")
        members = dispatch.source_members()
        self.assertEqual([item["name"] for item in members],[worker.WORKER_NAME,worker.NAME+".json",worker.LOADER_NAME])
        self.assertLess(len(json.dumps(members).encode("ascii")),65536)
        self.assertIn("THREE_MEMBERS",dispatch.INSTALL_STATE)
        task = dispatch.description()
        self.assertEqual((task["cpu"],task["ram_mib"],task["allowed_nodes"],task["result_sync"]),(1,8192,["node002"],False))
        self.assertTrue(task["command"].startswith("timeout 600s "))
        self.assertIn(dispatch.PYTHON+" -I -B ",task["command"])
        self.assertNotIn(worker.OLD_PYTHON.as_posix(),task["command"])
        self.assertEqual(task["argv"][task["argv"].index("--max-auto-retry")+1],"0")


if __name__ == "__main__": unittest.main()
