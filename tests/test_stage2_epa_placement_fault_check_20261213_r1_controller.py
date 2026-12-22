"""Two synthetic pilot-to-check handoffs; no launch or stored data."""
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import json
import shlex

from scripts.revision import submit_stage2_epa_placement_fault_check_once_20261213_r1 as a
from tests.test_stage2_epa_placement_fault_check_admission_20261213_r1 import synthetic,observation
from tests.test_sensing_v3_operational_folds_20261213_r1 import queue_row


class PilotCheckController(TestCase):
    def test_original_only_and_declared_size(self):
        for case in a.w.CASES:
            req,spec,installed,prepared=synthetic(case)
            p=a.pilot
            node,t=req["node"],req["task_id"]
            rec=dict(p.descriptor(spec,case,node),state=a.c.original.SUBMITTED,task_id=t,result_sync=False,
                     scientific_acceptance=False)
            original=p.BASE+"_originals/"+case+"/complete.json"
            copy=dict(task_id=t,node=node,case=case,state="PILOT_FIRST_COPY_PENDING_STORED_CHECK",original=original,
                      scientific_acceptance=False,original_bytes=req["original_bytes"],original_exit_code=0,
                      original_exit_token_matches=True,first_copy_bytes_compared=True)
            data={p.path(case,"receipt"):rec,p.path(case,"first_copy"):copy,
                  p.path(case,"collect.disposition"):dict(copy),original:req["expected"]}
            with patch.object(a,"read",side_effect=data.__getitem__):
                bound=a.original(spec,case)
                self.assertEqual(bound,req)
                item=a.descriptor(bound)
                self.assertEqual(item["allowed_nodes"],[node])
                self.assertEqual(json.loads(shlex.split(item["cmd"])[-2]),req)
                self.assertEqual(a.pack()[1],prepared["members"])
                self.assertLessEqual(len(a.pack()[0]),65536)
                data[p.path(case,"receipt")]["node"]="node006"
                with self.assertRaisesRegex(RuntimeError,"receipt"):
                    a.original(spec,case)

    def test_no_rerun(self):
        case=a.w.CASES[0]
        req,spec,installed,prepared=synthetic(case)
        facts=observation(a.admission.request(req,spec,installed,prepared))
        row=queue_row(a.descriptor(req),status="queued",node=None,started_at=None,finished_at=None,exit_code=None)
        with patch.object(a,"read",side_effect=[installed,prepared]),patch.object(a,"save"), \
             patch.object(a,"original",return_value=req),patch.object(a.prior,"no_existing") as absent, \
             patch.object(Path,"exists",return_value=False) as exists,patch.object(a.access,"KeyObservationSession"), \
             patch.object(a.c.protocol,"keys"),patch.object(a.access.transport,"python_command",return_value="mock"), \
             patch.object(a,"retain",return_value=facts),patch.object(a.records,"exact_queue_records",return_value={"t99999":row}), \
             patch.object(a.subprocess,"run",return_value=SimpleNamespace(returncode=0,stdout="submitted t99999",stderr="")) as call:
            rec=a.submit(spec,case)
            self.assertEqual(rec["node"],req["node"])
            self.assertNotEqual(rec["task_id"],req["task_id"])
            self.assertIn("--no-auto-requeue",call.call_args.args[0])
            self.assertEqual(absent.call_count,2)
            exists.return_value=True
            with self.assertRaisesRegex(RuntimeError,"consumed"):
                a.submit(spec,case)
            self.assertEqual(call.call_count,1)

    def test_distinct_exit_required_before_first_copy(self):
        case=a.w.CASES[1]
        req,spec,_,_=synthetic(case)
        item=a.descriptor(req)
        rec=dict(item,state=a.c.original.SUBMITTED,task_id="t99999",result_sync=False,scientific_acceptance=False)
        row=queue_row(item)
        wrong=dict(task_id=req["task_id"],node=req["node"],original_exit_code=0,original_exit_token_matches=True)
        with patch.object(a,"read",return_value=rec),patch.object(a,"save"),patch.object(a,"original",return_value=req), \
             patch.object(Path,"exists",return_value=False),patch.object(a.records,"exact_queue_records",return_value={"t99999":row}), \
             patch.object(a.access,"KeyObservationSession"),patch.object(a.c.protocol,"keys"), \
             patch.object(a.access.transport,"python_command",return_value="mock"),patch.object(a,"retain",return_value=wrong), \
             patch.object(Path,"mkdir") as create:
            with self.assertRaisesRegex(RuntimeError,"different original exit"):
                a.collect(spec,case)
            create.assert_not_called()
