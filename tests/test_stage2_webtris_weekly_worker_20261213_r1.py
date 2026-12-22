"""In-memory artificial WebTRIS block and exclusive report, no remote or real inputs."""
import io
import json
from pathlib import PurePosixPath
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np
from tests.test_stage2_webtris_matched_placement_window_analysis_20261125_r1 import fixture, w
from scripts.revision import stage2_webtris_weekly_worker_20261213_r1 as worker


def synthetic_block():
    _,report,ledger,columns,points,arrays = fixture()[0][0]
    loss = arrays["model_sse"]
    # Large, localized adverse errors coexisting with a much smaller sentinel series.
    for k,sse in ((372,8.3741258109e11),(492,6.4219471836123e14),(520,5.719485901712e14)):
        col = 2*w.BUDGETS.index(k)
        loss[12,col] += sse
        points[col]["model_sse"] = float(loss[:,col].sum())
    inputs = worker.source_inputs()
    data = {}
    def path(key):
        return inputs["deterministic/"+key]["path"]
    for k,obj in zip(worker.JSON_KEYS,(report,ledger,columns,points),strict=True):
        data[path(k+".json")] = json.dumps(obj).encode()
    for key in worker.ARRAY_KEYS:
        stream = io.BytesIO()
        np.save(stream,arrays[key],allow_pickle=False)
        data[path(key+".npy")] = stream.getvalue()
    return data


def memory_path(data):
    class Memory(PurePosixPath):
        def resolve(self):
            return self
        def is_file(self):
            return str(self) in data
        def stat(self):
            return SimpleNamespace(st_size=len(data[str(self)]))
        def read_bytes(self):
            return data[str(self)]
        def mkdir(self,*,parents,exist_ok):
            if not parents or exist_ok or str(self) in data:
                raise FileExistsError(str(self))
            data[str(self)] = None
        def open(self,mode):
            if mode!="xb" or str(self) in data:
                raise FileExistsError(str(self))
            return SimpleWriter(str(self))

    class SimpleWriter(io.BytesIO):
        def __init__(self,key):
            super().__init__()
            self.key = key
        def __exit__(self,*args):
            data[self.key] = self.getvalue()
            super().__exit__(*args)

    return Memory


class WeeklyWorker(TestCase):
    def test_source_visibility_from_unrelated_directory(self):
        required = worker.source_inputs()
        source = required.pop("window_source")
        self.assertEqual(required,worker.weekly.source_inputs(w))
        self.assertEqual(len(required),7)
        self.assertEqual(source["path"],str(w.SNAPSHOT/(w.NAME+".py")))
        data = {source["path"]:b"x"*17355}
        prior = SimpleNamespace(**dict(vars(w),__file__=source["path"]))
        loader = Mock()
        with patch.object(worker,"Path",memory_path(data)), \
             patch.object(worker.importlib.util,"spec_from_file_location",return_value=loader) as bind, \
             patch.object(worker.importlib.util,"module_from_spec",return_value=prior):
            self.assertIs(worker.window_module(),prior)
            bind.assert_called_once_with(w.NAME,PurePosixPath(source["path"]))
            loader.loader.exec_module.assert_called_once_with(prior)
            data[source["path"]] = b"x"*17354
            with self.assertRaisesRegex(ValueError,"t38207"):
                worker.window_module()
            self.assertEqual(bind.call_count,1)

    def test_native_three_arrays_to_compact_publication(self):
        data = synthetic_block()
        np_load = np.load
        def read_only(path,*,mmap_mode,allow_pickle):
            self.assertEqual(mmap_mode,"r")
            self.assertFalse(allow_pickle)
            return np_load(io.BytesIO(path.read_bytes()),allow_pickle=False)
        with patch.object(worker,"Path",memory_path(data)), patch.object(worker.np,"load",side_effect=read_only) as load:
            result = worker.run("t99999","node003",w)
            self.assertEqual(load.call_count,3)
            result.update(elapsed_seconds=123.016835501124,peak_rss_kib=123456)
            size = worker.publish(result)
            with self.assertRaises(FileExistsError):
                worker.publish(result)
        path = str(worker.OUTPUT/worker.CASE/"complete.json")
        self.assertEqual(size,len(data[path]))
        self.assertLessEqual(size,32768)
        print("Synthetic complete.json bytes:",size)
        report = json.loads(data[path])
        self.assertEqual(report,result)
        self.assertTrue(all(report[k]==v for k,v in worker.expected("t99999","node003").items()))
        self.assertEqual([len(report[k]) for k in ("pooled","weekly","changes")],[32,96,8])
        row, = (r for r in report["weekly"] if r[:3]==[492,"all_network",2])
        self.assertEqual(row[8],[12])
        self.assertGreater(row[7],.9)
        diff, = (r for r in report["changes"] if r[:3]==[492,520,"all_network"])
        self.assertLess(diff[3],0)

    def test_absent_member_node_and_size_holds(self):
        with self.assertRaises(ValueError):
            worker.expected("t99999","node007")
        with self.assertRaises(ValueError):
            worker.expected("t30982","node002")
        data = synthetic_block()
        data.pop(str(worker.SOURCE/"ledger.json"))
        with patch.object(worker,"Path",memory_path(data)):
            with self.assertRaisesRegex(ValueError,"ledger"):
                worker.run("t99999","node004",w)
            with self.assertRaisesRegex(ValueError,"32 KiB"):
                worker.publish(dict(note="x"*32768))
            self.assertNotIn(str(worker.OUTPUT/worker.CASE),data)
