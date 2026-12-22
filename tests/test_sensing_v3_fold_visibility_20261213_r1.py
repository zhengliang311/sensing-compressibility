"""In-memory V3 node only; no network, process launch or observed responses."""
from contextlib import ExitStack, redirect_stdout
import io
import json
import os
from pathlib import PurePosixPath
import socket
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests.test_sensing_v3_fold_worker_20261213_r1 import setup_fold, PLAN, TRAINING
import sensing_v3_fold_visibility_20261213_r1 as visibility

delivery, worker = visibility.delivery, visibility.worker


def setup(family):
    packet, _, _, prior, _ = setup_fold("operational", family)
    for k,t in delivery.TASKS.items():
        packet["cases"][k]["task_id"] = t
    _, members = delivery.pack(packet)
    ready = dict(state="V3_OPERATIONAL_SOURCE_INSTALLED_ONLY",members=members,
                 first_copy_bytes_compared=True,scientific_execution=False)
    forecast = dict(spec=prior, schema=worker.NAME, training=packet, state=worker.STATE["predict"],
                    node="node002", runtime=worker.RUNTIME, uid=1004,gid=1008, future_read=False,
                    scheduler_task_id="t100",artifact_bytes=6543)
    return packet, ready, forecast


def simulate(q, *, misplaced=None):
    snapshot = worker.SNAPSHOT
    sizes = {snapshot/m["name"]:m["bytes"] for m in q["installed"]["members"]}
    sizes.update({PurePosixPath(r["path"]):r.get("exact_bytes",1000) for r in q["inputs"].values()})
    metadata = {snapshot/"SOURCE_READY.json":q["installed"],snapshot/worker.PLAN:PLAN,
                snapshot/worker.TRAIN:TRAINING,snapshot/(q["packet"]["panel"]+".training.json"):q["packet"]}

    class MemoryPath(PurePosixPath):
        def read_text(self, **kw):
            if self == PurePosixPath("/proc/meminfo"):
                return "MemAvailable: 4194304 kB"
            if self not in metadata:
                raise AssertionError("unexpected open "+str(self))
            return json.dumps(metadata[self])

        def resolve(self):
            return self

        def exists(self):
            return self in sizes

        def stat(self):
            return SimpleNamespace(st_size=sizes[self])

        def is_file(self):
            return self in sizes

    with ExitStack() as stack:
        for m in delivery.MODULES:
            path = ("/wrong/" if m == misplaced else str(snapshot)+"/")+m+".py"
            stack.enter_context(patch.object(sys.modules[m],"__file__",path))
        for p in (patch("pathlib.Path",MemoryPath),patch.object(sys,"path",list(sys.path)),
                  patch.object(sys,"executable",str(worker.PYTHON)),patch.object(sys,"version","3.10.14"),
                  patch.object(worker.np,"__version__","2.1.3"),
                  patch.object(sys,"argv",["-",json.dumps(q)]),
                  patch.object(socket,"gethostname",return_value="node001"),
                  patch.object(os,"access",return_value=True),patch.object(os,"getuid",create=True,return_value=1004),
                  patch.object(os,"getgid",create=True,return_value=1008),
                  patch.object(os,"sched_getaffinity",create=True,return_value={1,2}),
                  patch.object(os,"getloadavg",create=True,return_value=(1.,1.,1.)),
                  patch.dict(os.environ,OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")):
            stack.enter_context(p)
        out = stack.enter_context(redirect_stdout(io.StringIO()))
        exec(visibility.NODE,{})
        return json.loads(out.getvalue())


class OperationalVisibility(unittest.TestCase):
    def test_visibility_phase_and_prior(self):
        for family in ("EPA","EEA","WebTRIS"):
            packet, ready, forecast = setup(family)
            pred = visibility.request("node001",packet,ready,family,"predict")
            score = visibility.request("node001",packet,ready,family,"evaluate",prediction=forecast)
            self.assertTrue(set(pred["inputs"]).isdisjoint(score["inputs"]))
            self.assertEqual(len(pred["inputs"])+len(score["inputs"]),8)
            self.assertEqual(score["inputs"]["forecast"]["exact_bytes"],6543)
            if family == "EPA":
                self.assertEqual(set(pred["inputs"]),{"t30944","t30945"})
                self.assertEqual(set(score["inputs"]),{"t30797","t30802","t30798","t30803",
                                                       "forecast","prediction_summary"})
            for q in [pred,score]:
                facts = simulate(q)
                self.assertIs(visibility.check(q,facts),facts)
                self.assertFalse(facts["response_or_forecast_read"])

    def test_reject_wrong_stage_or_import(self):
        packet, ready, forecast = setup("EPA")
        with self.assertRaises(ValueError):
            visibility.request("node001",packet,ready,"WebTRIS","evaluate",prediction=forecast)
        q = visibility.request("node001",packet,ready,"EPA","predict")
        with self.assertRaisesRegex(RuntimeError,"source or runtime"):
            simulate(q,misplaced=delivery.MODULES[1])
        q["inputs"]["t30797"] = dict(path="not-for-this-phase",max_bytes=32768)
        with self.assertRaisesRegex(RuntimeError,"phase-specific"):
            simulate(q)

    def test_reject_capacity_and_artifact_size(self):
        packet, ready, forecast = setup("EEA")
        q = visibility.request("node001",packet,ready,"EEA","evaluate",prediction=forecast)
        facts = simulate(q)
        for bad in [dict(load1m=1.1),dict(mem_available_kib=4194303),
                    dict(input_bytes=dict(facts["input_bytes"],forecast=6544)),
                    dict(input_bytes=dict(facts["input_bytes"],t30944=32769))]:
            with self.assertRaises(ValueError):
                visibility.check(q,dict(facts,**bad))
