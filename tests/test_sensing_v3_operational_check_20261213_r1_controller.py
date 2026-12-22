"""Stored pair dispatch contract: synthetic metadata, no queue or remote calls."""
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import json
import shlex
from tests.test_sensing_v3_operational_check_20261213_r1 import inputs
from tests.test_sensing_v3_operational_folds_20261213_r1 import queue_row
import submit_sensing_v3_operational_check_once_20261213_r1 as a

c,w = a.c,a.w


def fixture(family):
    args,_ = inputs(family)
    _,pc,p,ec,e,packet,plan = args
    task,node = a.SCORES[family]
    ec.update(task_id=task,node=node)
    e.update(scheduler_task_id=task,node=node)
    item = dict(spec=e["spec"],node=node)
    root = a.evaluation.ORIGINALS/family
    key = family+".evaluate"
    data = {c.path(key,"receipt"):dict(item,task_id=task,result_sync=False,scientific_acceptance=False,state=c.original.SUBMITTED),
            c.path(key,"first_copy"):ec,c.path(key,"collect.disposition"):dict(ec),
            c.path(family,"first_copy"):pc,root/"predict"/"complete.json":p,
            root/"evaluate"/"complete.json":e,"configs/"+w.fold.PLAN:plan}
    return packet,item,data


def visibility(req,node):
    return dict(state="NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY",node=node,case=req["family"],uid=1004,gid=1008,
                inputs=[dict(role=k,path=v["path"],bytes=v.get("existing_observed_size",1),ready=True)
                        for k,v in w.required_inputs(req).items()],
                runtime=dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1"),source_bindings=w.source_bindings_expected(),
                resource_ready=True,arrays_read=False,scientific_execution=False,capacity_reserved=False,captured_epoch=1)


class CheckController(TestCase):
    def test_pair_identity_and_frozen_command(self):
        for family in a.SCORES:
            packet,item,data=fixture(family)
            with patch.object(c,"reviewed_packet",return_value=packet),patch.object(a,"read",side_effect=data.__getitem__), \
                 patch.object(a.evaluation,"work_order",return_value=(item,None)) as order:
                req=a.request_for(family)
                order.assert_called_once_with(family,a.SCORES[family][1],packet)
                cmd=shlex.split(a.descriptor(req,"node004")["cmd"])
                self.assertEqual(json.loads(cmd[-2]),req)
                self.assertEqual(cmd[-5:-2],["--family",family,"--request"])
                data[c.path(family+".evaluate","receipt")]["task_id"]="t46049"
                with self.assertRaisesRegex(RuntimeError,"evaluation original"):
                    a.request_for(family)
        with self.assertRaises(KeyError):
            a.request_for("EEA")

    def test_wire_and_actual_size_gate(self):
        wire,member=a.package()
        self.assertLessEqual(len(wire),65536)
        self.assertEqual([v["name"] for v in member],[w.NAME+".py",w.NAME+".json",w.VERIFIER+".py"])
        req=w.original_request(*inputs("WebTRIS")[0])
        facts=visibility(req,"node003")
        item=a.descriptor(req,"node003")
        a.check_admission(item,w.required_inputs(req),facts)
        facts["inputs"][-1]["bytes"]+=1
        with self.assertRaises(RuntimeError):
            a.check_admission(item,w.required_inputs(req),facts)

    def test_one_submit_and_consumption(self):
        req=w.original_request(*inputs("EPA")[0])
        item=a.descriptor(req,"node001")
        row=queue_row(item,status="queued",node=None,started_at=None,finished_at=None,exit_code=None)
        with patch.object(a,"request_for",return_value=req),patch.object(a,"save"), \
             patch.object(a,"read",return_value=a.prior.retained.prepared(a.package()[1])), \
             patch.object(a.prior,"no_existing") as absent,patch.object(Path,"exists",return_value=False) as exists, \
             patch.object(a.access,"KeyObservationSession"),patch.object(c.protocol,"keys"), \
             patch.object(a.access.transport,"python_command",return_value="mock"), \
             patch.object(a,"retain",return_value=visibility(req,"node001")), \
             patch.object(a.records,"exact_queue_records",return_value={"t99999":row}), \
             patch.object(a.subprocess,"run",return_value=SimpleNamespace(returncode=0,stdout="submitted t99999",stderr="")) as call:
            self.assertEqual(a.submit("EPA","node001")["task_id"],"t99999")
            self.assertIn("--no-auto-requeue",call.call_args.args[0])
            self.assertEqual(absent.call_count,2)
            exists.return_value=True
            with self.assertRaisesRegex(RuntimeError,"consumed"):
                a.submit("EPA","node001")
            self.assertEqual(call.call_count,1)

    def test_nonterminal_and_swapped_report(self):
        req=w.original_request(*inputs("EPA")[0])
        item=a.descriptor(req,"node003")
        receipt=dict(item,state=c.original.SUBMITTED,task_id="t99999",result_sync=False,scientific_acceptance=False)
        row=queue_row(item,status="running",exit_code=None,finished_at=None)
        bad=dict(task_id="t99999",node="node003",original_exit_code=0,original_exit_token_matches=True,
                 state="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY",remote_path="wrong-family/complete.json")
        with patch.object(a,"request_for",return_value=req),patch.object(a,"save"),patch.object(a,"read",return_value=receipt), \
             patch.object(Path,"exists",return_value=False),patch.object(a.access,"KeyObservationSession") as session, \
             patch.object(c.protocol,"keys"),patch.object(a.access.transport,"python_command",return_value="mock"), \
             patch.object(a.records,"exact_queue_records",return_value={"t99999":row}),patch.object(a,"retain",return_value=bad):
            self.assertEqual(a.collect("EPA")["state"],c.original.NOT_TERMINAL)
            session.assert_not_called()
            row.update(status="done",exit_code=0,finished_at=3)
            with self.assertRaisesRegex(RuntimeError,"verification file differs"):
                a.collect("EPA")
