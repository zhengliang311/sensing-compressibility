"""Only synthetic compact panels: admission, delivery, one-shot dispatch and original summary binding."""
import base64
from contextlib import ExitStack
import json
from pathlib import Path
import shlex
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from tests.test_sensing_v3_sensitivity_summary_20261213_r1 import records, w
from tests.test_sensing_v3_operational_folds_20261213_r1 import queue_row
import submit_sensing_v3_sensitivity_summary_once_20261213_r1 as a

c,ck = a.c,a.check


class PanelController(TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.data = {}
        self.stack.enter_context(patch.object(c,"read",side_effect=self.data.__getitem__))
        plan, rows = records()
        for f,row in rows.items():
            d, report, cp = self.data,row["report"],row["first_copy"]
            req=report["originals"]
            pred,host = ck.w.ORIGINALS[f]
            req["predict"].update(task_id=pred,node=host)
            req["prediction_task"]=row["independent"]["prediction_task"]=pred
            item=ck.descriptor(req,cp["node"])
            report.update(item["spec"]["expected_complete"],uid=1004,gid=1008,runtime=w.RUNTIME)
            row["main"]["independent_record"]=ck.path(f,"acceptance_independent").relative_to(c.LOCAL).as_posix()
            d[ck.path(f,"receipt")]=dict(item,state=c.original.SUBMITTED,task_id=cp["task_id"],
                                          result_sync=False,scientific_acceptance=False)
            d[ck.path(f,"first_copy")]=cp
            d[ck.path(f,"collect.disposition")]=cp.copy()
            d[ck.path(f,"acceptance_main")]=row["main"]
            d[ck.path(f,"acceptance_independent")]=row["independent"]
            d[c.LOCAL/cp["original"]]=report

    def test_one_order_with_fifteen_distinct_ids(self):
        req=a.request_for(w.CASE)
        item=a.descriptor(req,"node003")
        self.assertEqual(len(a.prior_tasks(item)),15)
        self.assertEqual(json.loads(shlex.split(item["cmd"])[-2]),req)
        self.assertEqual(set(w.required_inputs(req)),{"plan","runtime",*w.panel.SENSITIVITY})
        self.assertEqual(c.arguments(item)[-2:],["--ram-resource-family",item["signature"]])
        self.assertLess(len(a.compact(req)),5000)
        self.assertNotIn("table",req)
        with self.assertRaises(ValueError):
            a.request_for("EPA")

    def test_incomplete_or_mixed_inputs_before_install(self):
        for key,field in (("receipt","task_id"),("collect.disposition","node"),
                          ("acceptance_main","independent_record"),("acceptance_independent","evaluation_task")):
            doc=self.data[ck.path("WebTRIS",key)]
            with patch.dict(doc,{field:"unrelated"}),patch.object(Path,"exists",return_value=False), \
                 patch.object(a,"save") as save,patch.object(a.access,"KeyObservationSession") as session:
                with self.assertRaises((ValueError,RuntimeError)):
                    a.install(w.CASE)
                session.assert_not_called()
                save.assert_not_called()

    def test_bound_packet(self):
        body,members=a.package()
        self.assertEqual([r["name"] for r in members],[w.NAME+".py",w.NAME+".json",w.JOIN+".py"])
        self.assertLessEqual(len(body),65536)
        self.assertEqual(json.loads(base64.b64decode(json.loads(body)[1]["body_b64"])),w.definition())

    def test_admission_ram_one_shot_and_scoped_copy(self):
        f,node = w.CASE,"node001"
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
            a.check_admission(item,inputs,dict(facts,source_bindings=ck.w.source_bindings_expected()))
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
        body = w.encode(dict(expected,scheduler_task_id=row["id"],node=node,uid=1004,gid=1008,runtime=w.RUNTIME,
            strata={k:dict(errors=[[]]*32,paired=[[]]*24) for k in ("operational","synthetic")},elapsed_seconds=.75,max_rss_kib=12345))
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
