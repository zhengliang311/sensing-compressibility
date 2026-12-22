"""Synthetic metadata for the two fixed EPA placement/outage pilot routes only."""
from pathlib import Path
import shlex
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from scripts.revision import submit_stage2_epa_placement_fault_pilots_once_20261213_r1 as a
from tests.test_stage2_epa_placement_fault_pilot_admission_20261213_r1 import fixture, visibility
from tests.test_sensing_v3_operational_folds_20261213_r1 import queue_row


class PilotControl(TestCase):
    def setUp(self):
        self.candidate,self.spec,_,self.installed = fixture()

    def test_original_handoff_and_wrong_daily_totals(self):
        for case,k,n,nvalid in zip(a.w.CASES,(23,94),(24,16),([628980,110248],[2561885,328882])):
            item=a.descriptor(self.spec,case,"node004")
            argv=shlex.split(item["cmd"])
            self.assertEqual(argv[:2],["timeout","14400s"])
            self.assertEqual(argv[-3:],["--case",case,"--write"])
            saved=a.expected(self.spec,case,"node004","t99999")
            self.assertEqual((saved["original_budget"],saved["valid_counts"]),(k,nvalid))
            saved.update(computed_owner_coordinates=n-1,aliases=1,daily_columns=2*(n-1),
                         worker_peak_rss_KiB=123456,elapsed_seconds=1.0)
            copied=dict(task_id="t99999",node="node004",original_bytes=len(a.compact(saved)),
                        original_exit_code=0,original_exit_token_matches=True,first_copy_bytes_compared=True)
            check=a.check.original_request(case,"t99999","node004",copied,saved)
            self.assertEqual(a.check.specification(check)["expected_complete"]["paired_columns"],2*n)
            with self.assertRaises(ValueError):
                a.check.original_request(case,"t99999","node004",copied,dict(saved,valid_counts=nvalid[::-1]))
        with self.assertRaises(ValueError):
            a.descriptor(self.candidate["worker_spec"],a.w.CASES[0],"node001")

    def test_case_scoped_submit_and_no_replay(self):
        case=a.w.CASES[1]
        item=a.descriptor(self.spec,case,"node003")
        facts=visibility(a.admission.request("node003",case,self.spec,self.installed),self.candidate)
        row=queue_row(item,status="queued",node=None,started_at=None,finished_at=None,exit_code=None)
        def read(key):
            return self.candidate if key==a.admission.BINDING else self.installed
        with patch.object(a,"read",side_effect=read),patch.object(a,"save") as saved, \
             patch.object(a.prior,"no_existing") as absent,patch.object(Path,"exists",return_value=False) as exists, \
             patch.object(a.access,"KeyObservationSession"),patch.object(a.c.protocol,"keys"), \
             patch.object(a.access.transport,"python_command",return_value="mock"),patch.object(a,"retain",return_value=facts), \
             patch.object(a.records,"exact_queue_records",return_value={"t99999":row}), \
             patch.object(a.subprocess,"run",return_value=SimpleNamespace(returncode=0,stdout="submitted t99999",stderr="")) as call:
            receipt=a.submit(self.spec,case,"node003")
            self.assertEqual(receipt["task_id"],"t99999")
            self.assertEqual(absent.call_count,2)
            self.assertIn("--no-auto-requeue",call.call_args.args[0])
            self.assertEqual({x.args[0] for x in saved.call_args_list},{case})
            exists.return_value=True
            with self.assertRaisesRegex(RuntimeError,"consumed"):
                a.submit(self.spec,case,"node003")
            self.assertEqual(call.call_count,1)

    def test_no_pull_when_pending_or_swapped(self):
        case=a.w.CASES[0]
        item=a.descriptor(self.spec,case,"node001")
        rec=dict(item,state=a.c.original.SUBMITTED,task_id="t99999",result_sync=False,scientific_acceptance=False)
        row=queue_row(item,status="running",exit_code=None,finished_at=None)
        with patch.object(a,"read",return_value=rec),patch.object(Path,"exists",return_value=False), \
             patch.object(a.records,"exact_queue_records",return_value={"t99999":row}), \
             patch.object(a.access,"KeyObservationSession") as session:
            self.assertEqual(a.collect(self.spec,case)["state"],a.c.original.NOT_TERMINAL)
            with self.assertRaisesRegex(ValueError,"wrong pilot receipt"):
                a.collect(self.spec,a.w.CASES[1])
            session.assert_not_called()
