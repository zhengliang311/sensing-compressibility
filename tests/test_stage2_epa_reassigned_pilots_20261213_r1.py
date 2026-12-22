"""Synthetic pre-launch moves. No queue, remote connection or output files."""
import base64
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import mock_open, patch

from scripts.revision import submit_stage2_epa_placement_fault_check_once_20261213_r1 as check
from scripts.revision import stage2_epa_placement_fault_expansion_inputs_20261213_r1 as expansion
from tests.test_sensing_v3_operational_folds_20261213_r1 import queue_row


pilot = check.pilot
MOVES = (("L1__full_training", "t46055", "node004", "node002"),
         ("L2__full_training", "t46056", "node006", "node005"))


def move(spec, case, task, old, new):
    receipt = dict(pilot.descriptor(spec, case, old), task_id=task, state=check.c.original.SUBMITTED,
                   scientific_acceptance=False, result_sync=False)
    change = dict(original_receipt=dict(receipt), before=dict(status="queued", node=None, started_at=None),
                  to_node=new, admission=dict(case=case, output=receipt["output"], node=new, output_absent=True,
                                            state="EPA_PLACEMENT_FAULT_VISIBILITY_ONLY"))
    return receipt, change


class ReassignedPilots(TestCase):
    @classmethod
    def setUpClass(cls):
        # Only the static protocol, not a real receipt or a completed run.
        cls.spec = json.loads((Path(__file__).resolve().parents[1]/pilot.RELEASE).read_bytes())

    def test_first_copy_check_and_expansion_follow_actual_node(self):
        for case, task, old, new in MOVES:
            with self.subTest(case=case):
                receipt, change = move(self.spec, case, task, old, new)
                data = {pilot.path(case, "receipt"):receipt, pilot.path(case, "reassignment."+task):change}
                item = pilot.descriptor(self.spec, case, new)
                row = queue_row(item, id=task, log_path="/tmp/sched_"+task+".log",
                                exit_status_path="/tmp/scheduleurm_exit_"+task+"_mock")
                report = pilot.expected(self.spec, case, new, task)
                n = report["nominal_conditions"] - 1
                report.update(computed_owner_coordinates=n, daily_columns=2*n, aliases=1,
                              elapsed_seconds=1., worker_peak_rss_KiB=12345)
                body = pilot.compact(report).encode()
                reply = dict(task_id=task,node=new,original_exit_code=0,original_exit_token_matches=True,
                             state="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY",bytes=len(body),
                             data_base64=base64.b64encode(body).decode(),remote_path=item["output"]+"/complete.json")
                output = mock_open(read_data=body)
                with patch.object(Path,"is_file",return_value=True), patch.object(Path,"exists",return_value=False), \
                     patch.object(Path,"mkdir"), patch.object(Path,"open",output), patch.object(pilot,"save"), \
                     patch.object(pilot,"read",side_effect=data.__getitem__), patch.object(check,"read",side_effect=data.__getitem__), \
                     patch.object(pilot.records,"exact_queue_records",return_value={task:row}), \
                     patch.object(pilot.access,"KeyObservationSession") as session, patch.object(pilot.c.protocol,"keys"), \
                     patch.object(pilot.access.transport,"python_command",return_value="mock"), patch.object(pilot,"retain",return_value=reply):
                    copied = pilot.collect(self.spec, case)
                    self.assertEqual(session.return_value.__enter__.return_value.node.call_args.args[0],new)
                    output().write.assert_called_once_with(body)
                    data[pilot.path(case,"first_copy")] = copied
                    data[pilot.path(case,"collect.disposition")] = dict(copied)
                    data[copied["original"]] = report
                    req = check.original(self.spec,case)
                    self.assertEqual((receipt["node"],receipt["allowed_nodes"],req["task_id"]),(old,[old],task))
                    self.assertEqual(check.descriptor(req)["allowed_nodes"],[new])
                    checked = dict(check.w.specification(req)["expected_complete"],scheduler_task_id="t99990")
                    ids = dict(case=case,pilot_task_id=task,verification_task_id="t99990")
                    expansion._decisions(case,ids,dict(ids),report,checked)
                    with self.assertRaises(ValueError):
                        expansion._decisions(case,ids,dict(ids),report,dict(checked,node=old))
                    for field in ("first_copy","collect.disposition"):
                        data[pilot.path(case,field)]["node"] = old
                    with self.assertRaisesRegex(ValueError,"copy and pilot"):
                        check.original(self.spec,case)

    def test_reject_prior_launch_or_inconsistent_admission(self):
        for case, task, old, new in MOVES:
            receipt, change = move(self.spec, case, task, old, new)
            for bad in (dict(change,before=dict(change["before"],started_at=1)),
                        dict(change,before=dict(change["before"],node=old,status="running")),
                        dict(change,admission=dict(change["admission"],node=old)),
                        dict(change,original_receipt=dict(receipt,task_id="t99991"))):
                with self.subTest(case=case), patch.object(Path,"is_file",return_value=True), \
                     patch.object(pilot,"read",return_value=bad), self.assertRaisesRegex(ValueError,"reassignment"):
                    pilot.execution_node(case,receipt)
