"""In-memory sensitivity controller bindings. No live scheduler, files of results or host calls."""
import base64
from contextlib import ExitStack
import json
from pathlib import Path
import shlex
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from tests.test_sensing_v3_sensitivity_check_20261213_r1 import example, encode
from tests.test_sensing_v3_response_read_20261213_r1 import TRAIN
from tests.test_sensing_v3_operational_folds_20261213_r1 import queue_row
import submit_sensing_v3_sensitivity_check_once_20261213_r1 as a

w,c = a.w,a.c


class SensitivityController(TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.data = {}
        self.stack.enter_context(patch.object(c,"read",side_effect=self.data.__getitem__))

    def pair(self,family):
        args,_ = example(family)
        key = c.scope(w.PANEL,family)
        score = key+".evaluate"
        packet = args["packet"]
        for case,row in packet["cases"].items():
            row["fit_task"] = TRAIN[case]["fit_task"]
        members = [dict(name=name,bytes=177) for name in c.delivery.NAMES]
        self.stack.enter_context(patch.object(c.delivery,"pack",return_value=(b"",members)))
        self.stack.enter_context(patch.object(a.evaluation,"reviewed_packet",return_value=packet))
        d = self.data
        d["configs/"+w.fold.PLAN] = args["plan"]
        d[c.path(c.SOURCE,"prepared")] = dict(state="V3_OPERATIONAL_SOURCE_INSTALLED_ONLY",
            members=members,first_copy_bytes_compared=True,scientific_execution=False)
        d[c.path(c.ADDED,"prepared")] = c.packet_bytes(packet)[1]
        d[c.path(key,"prediction_main")] = args["main"]
        d[c.path(key,"prediction_independent")] = args["independent"]
        for name,phase in ((key,"prediction"),(score,"evaluation")):
            copy = args[phase+"_copy"]
            d[c.LOCAL/copy["original"]] = args[phase+"_summary"]
            d[c.path(name,"first_copy")] = copy
            d[c.path(name,"collect.disposition")] = dict(copy)
        pred,node = w.ORIGINALS[family]
        d[c.path(key,"receipt")] = dict(c.descriptor(family,node,w.PANEL),task_id=pred,
            state=c.original.SUBMITTED,result_sync=False,scientific_acceptance=False)
        item,_ = a.evaluation.work_order(family,"node002",packet)
        d[c.path(score,"receipt")] = dict(item,**args["evaluation_receipt"])
        return key,score

    def test_bound_five_and_frozen_pair(self):
        for family in w.ORIGINALS:
            with self.subTest(family=family):
                self.pair(family)
                req = a.request_for(family)
                self.assertEqual(req["evaluate"]["task_id"],"t99901")
                self.assertEqual(req["predict"]["task_id"],w.ORIGINALS[family][0])
                item = a.descriptor(req,"node003")
                cmd = shlex.split(item["cmd"])
                self.assertEqual(json.loads(cmd[-2]),req)
                self.assertEqual(cmd[-5:-2],["--family",family,"--request"])
                self.assertEqual(c.arguments(item)[-2:],["--ram-resource-family",item["signature"]])
                self.assertIn("/with_synthetic/",item["signature"])
                self.assertTrue(item["output"].startswith(str(w.OUTPUT)+"/"))
                self.assertNotIn(w.PREVIOUS,str(a.path(family,"receipt")))

    def test_prior_mismatch_before_install(self):
        for which,kind,field in (("pred","prediction_independent","independent"),("pred","receipt","signature"),
                                 ("pred","collect.disposition","node"),("score","receipt","cmd"),
                                 ("score","first_copy","task_id"),("score","collect.disposition","prediction_task")):
            key,score = self.pair("TAMU")
            self.data[c.path(key if which=="pred" else score,kind)][field] = "wrong"
            with self.subTest(kind=kind,field=field),patch.object(a,"save") as save, \
                    patch.object(Path,"exists",return_value=False),patch.object(a.access,"KeyObservationSession") as session:
                with self.assertRaises((RuntimeError,ValueError)):
                    a.install("TAMU")
                session.assert_not_called()
                save.assert_not_called()

    def test_separate_reviews_and_three_member_delivery(self):
        for name,kind in ((w.NAME+"_controller","controller"),(w.NAME,"worker"),(w.VERIFIER,"module")):
            script = a.CTRL if kind=="controller" else "scripts/revision/"+name+".py"
            review = name+"_worker" if kind=="worker" else name
            self.data["logs/"+review+"_independent_review.json"] = {"independent":"PASS",kind:script}
            self.data["logs/"+name+"_tests.json"] = dict({"main":"PASS",kind:script},
                python_exit=0,test_module="tests.test_"+name)
        a.reviewed()
        self.data[a.BASE+"_worker_independent_review.json"]["worker"] = w.PREVIOUS
        with self.assertRaisesRegex(RuntimeError,"worker"):
            a.reviewed()
        wire,members = a.package()
        self.assertLessEqual(len(wire),65536)
        self.assertEqual([r["name"] for r in members],[w.NAME+".py",w.NAME+".json",w.VERIFIER+".py"])
        self.assertEqual([len(base64.b64decode(r["body_b64"])) for r in json.loads(wire)],[r["bytes"] for r in members])

    def test_admission_ram_one_shot_and_scoped_copy(self):
        f,node = "SimBench","node001"
        self.pair(f)
        req = a.request_for(f)
        item = a.descriptor(req,node)
        self.data[a.path(a.SOURCE,"prepared")] = a.prior.retained.prepared(a.package()[1])
        inputs = w.required_inputs(req)
        facts = dict(state="NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY",node=node,case=f,uid=1004,gid=1008,
            inputs=[dict(role=k,path=r["path"],bytes=r.get("existing_observed_size",1),ready=True)
                    for k,r in inputs.items()],runtime=dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1"),
            source_bindings=w.source_bindings_expected(),resource_ready=True,arrays_read=False,
            scientific_execution=False,capacity_reserved=False,captured_epoch=1)
        with self.assertRaisesRegex(RuntimeError,"original files"):
            a.check_admission(item,inputs,dict(facts,source_bindings=w.prior.source_bindings_expected()))
        row = queue_row(item,ram_resource_family=item["signature"])
        def save(family,label,obj):
            path = a.path(family,label)
            self.assertNotIn(path,self.data)
            self.data[path] = obj
        for p in (patch.object(a,"save",side_effect=save),patch.object(c.protocol,"keys"),
                  patch.object(a.prior,"no_existing"),patch.object(Path,"exists",lambda path:path in self.data),
                  patch.object(a.records,"exact_queue_records",return_value={row["id"]:row}),
                  patch.object(a.access.transport,"python_command",return_value="mock")):
            self.stack.enter_context(p)
        session = self.stack.enter_context(patch.object(a.access,"KeyObservationSession"))
        send = self.stack.enter_context(patch.object(a.subprocess,"run",return_value=SimpleNamespace(
            returncode=0,stderr="",stdout="submitted t99999")))
        remote = session.return_value.__enter__.return_value.node
        remote.return_value = SimpleNamespace(returncode=0,stderr="",stdout=json.dumps(facts))
        self.assertEqual(a.submit(f,node)["task_id"],row["id"])
        self.assertIn("--no-auto-requeue",send.call_args.args[0])
        with self.assertRaisesRegex(RuntimeError,"consumed"):
            a.submit(f,node)
        self.assertEqual(send.call_count,1)
        row.update(ram_mb=512)
        with self.assertRaisesRegex(RuntimeError,"memory"):
            a.collect(f)
        row.update(ram_mb=4096,launch_fail_count=1)
        with self.assertRaisesRegex(RuntimeError,"reconciliation"):
            a.collect(f)
        self.assertEqual(remote.call_count,1)
        row.update(launch_fail_count=0)
        expected = item["spec"]["expected_complete"]
        body = encode(dict(expected,scheduler_task_id=row["id"],node=node,uid=1004,gid=1008,runtime=w.fold.RUNTIME,
            table=dict(rows=[[]]*expected["checked_metric_sets"]),elapsed_seconds=.75,max_rss_kib=12345))
        remote.return_value = SimpleNamespace(returncode=0,stderr="",stdout=json.dumps(dict(node=node,task_id=row["id"],
            state="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY",remote_path=item["spec"]["complete"],
            original_exit_code=0,original_exit_token_matches=True,bytes=len(body),data_base64=base64.b64encode(body).decode())))
        with patch.object(a,"request_for",return_value=req),patch.object(Path,"mkdir"), \
             patch.object(Path,"open") as file,patch.object(Path,"read_bytes",return_value=body):
            result = a.collect(f)
            file.assert_called_once_with("xb")
            self.assertEqual(result["original"],a.BASE+"_originals/"+f+"/complete.json")
            self.assertFalse(result["scientific_acceptance"])
            with self.assertRaisesRegex(RuntimeError,"consumed"):
                a.collect(f)
        self.assertEqual(remote.call_count,2)
