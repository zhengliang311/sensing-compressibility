"""New with-synthetic panel. Metadata-only fixtures, no server I/O or science."""
from contextlib import ExitStack, redirect_stdout
from copy import deepcopy
from io import BytesIO, StringIO
import json
import os
from pathlib import Path, PurePosixPath
import shlex
import socket
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests.test_sensing_v3_operational_folds_20261213_r1 import c,queue_row,simulate


class Sensitivity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=c.bind(c.read(c.MAIN),c.read(c.INDEPENDENT))
        cls.power=c.read(c.POWER_MAIN)
        cls.other=c.read(c.POWER_INDEPENDENT)
        cls.ready=c.read(c.path(c.SOURCE,"prepared"))
        cls.packet=c.sensitivity_packet(cls.base,cls.power,cls.other,cls.ready)

    def test_decisions_are_separate(self):
        self.assertEqual(len(self.packet["cases"]),6)
        self.assertEqual(len(self.base["cases"]),4)
        for field,bad in (("task_id","t46049"),("original_exit_code",1),("ratio",0)):
            other=deepcopy(self.other)
            other["cases"]["simbench_power_L0"][field]=bad
            with self.assertRaises(ValueError):
                c.sensitivity_packet(self.base,self.power,other,self.ready)
        with self.assertRaises(ValueError):
            c.sensitivity_packet(self.base,self.power,self.other,dict(self.ready,members=[]))
        with self.assertRaises(ValueError):
            c.descriptor("TAMU","node001")

    def test_append_only_missing_packet(self):
        body,result=c.packet_bytes(self.packet)
        files={c.worker.SNAPSHOT/r["name"]:SimpleNamespace(st_size=r["bytes"]) for r in self.ready["members"]}
        slot=c.worker.SNAPSHOT/result["name"]
        original=set(files)
        ready_path=c.worker.SNAPSHOT/"SOURCE_READY.json"
        class Remote(PurePosixPath):
            def stat(self):return files[self]
            def exists(self):return self in files
            def read_bytes(self):
                if self==ready_path:return json.dumps(cast).encode()
                if self!=slot:raise AssertionError("not the new packet")
                return files[self]
            def open(self,mode):
                path=self
                if path!=slot or mode!="xb" or path in files:raise AssertionError("not a first write")
                class Buffer(BytesIO):
                    def close(self):
                        if not self.closed:files[path]=self.getvalue()
                        super().close()
                return Buffer()
        cast=self.ready
        with ExitStack() as stack:
            for item in (patch("pathlib.Path",Remote),patch.object(socket,"gethostname",return_value="zndx"),
                         patch.object(os,"getuid",create=True,return_value=1004),
                         patch.object(os,"getgid",create=True,return_value=1008),
                         patch.object(sys,"argv",["-",json.dumps(self.ready),str(len(body))]),
                         patch.object(sys,"stdin",SimpleNamespace(buffer=BytesIO(body)))):
                stack.enter_context(item)
            out=stack.enter_context(redirect_stdout(StringIO()))
            exec(c.ADD_PACKET,{})
            self.assertEqual(json.loads(out.getvalue()),result)
            self.assertEqual(set(files)-original,{slot})
            self.assertEqual(files[slot],body)
            with self.assertRaisesRegex(RuntimeError,"occupied"):
                exec(c.ADD_PACKET,{})

    def test_five_new_fold_scopes(self):
        signatures=set()
        for family in (*c.FAMILIES,"TAMU","SimBench"):
            item=c.descriptor(family,"node001",c.SENSITIVITY)
            signatures.add(item["signature"])
            self.assertEqual(shlex.split(item["cmd"])[-6:],["--panel",c.SENSITIVITY,"--family",family,"--phase","predict"])
            self.assertTrue(item["output"].endswith("/with_synthetic/"+family+"/predict"))
            q=c.visibility.request("node001",self.packet,self.ready,family,"predict")
            held={t for k,v in c.worker.route.SOURCES.items() if self.packet["cases"][k]["features"]["holdout_family"]==family
                  for t in v.tasks}
            self.assertEqual(set(q["inputs"]),{t for v in c.worker.route.SOURCES.values() for t in v.tasks}-held)
            self.assertTrue(held.isdisjoint(q["inputs"]))
            self.assertEqual(len(q["inputs"]),4 if family=="EPA" else 7)
            c.visibility.check(q,simulate(q))
            self.assertEqual(c.arguments(item)[-2:],["--ram-resource-family",item["signature"]])
            self.assertNotEqual(c.scope(c.SENSITIVITY,family),family)
        self.assertEqual(len(signatures),5)

    def test_shared_non_fold_callers_and_scoped_ownership(self):
        item=c.descriptor("TAMU","node001",c.SENSITIVITY)
        row=queue_row(item,ram_resource_family=item["signature"])
        self.assertEqual(c.match(row,item,row["id"])["status"],"done")
        with self.assertRaisesRegex(RuntimeError,"family or memory"):
            c.match(dict(row,ram_mb=512),item,row["id"])
        basic=dict(item)
        del basic["spec"]
        self.assertNotIn("--ram-resource-family",c.arguments(basic))
        c.match(queue_row(basic),basic,row["id"])
        with patch.object(Path,"exists",return_value=True), patch.object(c.access,"KeyObservationSession") as session:
            for f,args in ((c.install,(self.packet,)),(c.submit,(self.packet,"EEA","node001")),
                           (c.collect,(self.packet,"EEA"))):
                with self.assertRaisesRegex(RuntimeError,"already attempted"):
                    f(*args)
            session.assert_not_called()

    def test_bound_submission_and_late_launch_hold(self):
        item=c.descriptor("EEA","node001",c.SENSITIVITY)
        facts=simulate(c.visibility.request("node001",self.packet,self.ready,"EEA","predict"))
        row=queue_row(item,ram_resource_family=item["signature"])
        key="with_synthetic.EEA"
        local={c.path(c.SOURCE,"prepared"):self.ready,c.path(c.ADDED,"prepared"):c.packet_bytes(self.packet)[1]}
        rd=c.read
        def read(p):return local[p] if p in local else rd(p)
        def save(f,label,value):
            self.assertEqual(f,key)
            self.assertNotIn(c.path(f,label),local)
            local[c.path(f,label)]=value
        with ExitStack() as stack:
            for x in (patch.object(c,"read",side_effect=read),patch.object(c,"save",side_effect=save),
                      patch.object(Path,"exists",return_value=False),patch.object(c.protocol,"keys"),
                      patch.object(c.records,"exact_queue_records",return_value={row["id"]:row}),
                      patch.object(c.original.prior,"no_existing")):
                stack.enter_context(x)
            session=stack.enter_context(patch.object(c.access,"KeyObservationSession"))
            session.return_value.__enter__.return_value.node.return_value=SimpleNamespace(
                returncode=0,stdout=json.dumps(facts),stderr="")
            cli=stack.enter_context(patch.object(c.subprocess,"run",return_value=SimpleNamespace(
                returncode=0,stderr="",stdout="submitted t99999")))
            self.assertEqual(c.submit(self.packet,"EEA","node001")["task_id"],"t99999")
            row["launch_fail_count"]=1
            with self.assertRaisesRegex(RuntimeError,"reconciliation"):
                c.collect(self.packet,"EEA")
            self.assertEqual(cli.call_count,1)
            self.assertEqual(session.call_count,1)
            self.assertNotIn(c.path(key,"readback_intent"),local)


if __name__=="__main__":
    unittest.main()
