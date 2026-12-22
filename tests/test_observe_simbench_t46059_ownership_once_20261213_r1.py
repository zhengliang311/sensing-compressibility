"""Synthetic metadata only: a timeout and a later PID do not disambiguate two writers."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import observe_simbench_t46059_ownership_once_20261213_r1 as o


class TestOwnership(unittest.TestCase):
    def setUp(self):
        self.record=dict(task=o.TASK,node=o.NODE,attempts=[dict(current=True,exit_present=True,launch_present=True)],
                         directory=dict(uid=1004),summary=dict(uid=1004,bytes=1500))

    def test_bind_only_acknowledged_placement(self):
        compile(o.SOURCE,"<placement metadata>","exec")
        item=o.control.descriptor(o.WORKER,o.GROUP,o.NODE)
        row=dict(item,id=o.TASK,remote_pids=[557613],started_at=1797140112.7643464,
                 exit_status_path="/tmp/scheduleurm_exit_t46059_"+"a"*24+".status",exit_status_token="example",
                 status="done",exit_code=0,protect_from_auto_eviction=True,est_vram_mb=0,skip_launch_staging=True)
        receipt=dict(item,state=o.control.c.original.SUBMITTED,task_id=o.TASK,result_sync=False,scientific_acceptance=False)
        history=dict(task=o.TASK,allowed_node=o.NODE,local_observations=[dict(launch_failures=1)])
        self.assertEqual(o.prepare(row,receipt,history),item["output"])
        for changes in (dict(status="running"),dict(remote_pids=[123]),dict(exit_status_path="other")):
            with self.assertRaises(ValueError):
                o.prepare(dict(row,**changes),receipt,history)

    def test_single_success_still_needs_original_exit_and_result(self):
        answer=o.disposition(self.record,0)
        self.assertEqual(answer["state"],"READY_FOR_ORIGINAL_COLLECTION_ONLY")
        self.assertFalse(answer["scientific_acceptance"])

    def test_earlier_unbound_writer_or_missing_publication_holds(self):
        for extra in (dict(current=False,exit_present=True,unbound_code=0),dict(current=False,launch_present=True)):
            other=dict(self.record,attempts=[*self.record["attempts"],extra])
            self.assertEqual(o.disposition(other,0)["state"],"HOLD_WRITER_OR_EXIT")
        for record,code in ((self.record,1),(dict(self.record,summary=None),0)):
            self.assertEqual(o.disposition(record,code)["state"],"HOLD_WRITER_OR_EXIT")
