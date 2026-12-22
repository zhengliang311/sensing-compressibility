"""New map handoffs only. Synthetic pilot results, no queue, connection or actual inputs."""
import json
from pathlib import Path
import shlex
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import submit_stage2_epa_placement_fault_map_once_20261213_r1 as a
from tests.test_stage2_epa_placement_fault_map_admission_20261213_r1 import fixture, synthetic
from tests.test_stage2_epa_placement_fault_expansion_20261213_r1 import synthetic as mock_orders
from tests.test_sensing_v3_operational_folds_20261213_r1 import queue_row

L1, L2 = a.w.CASES
NODE = "node003"


class MapController(TestCase):
    def test_complete_six_input_batch_round_trip(self):
        wire,members=a.pack()
        for case in (L1,L2):
            req, installed=fixture(case)
            self.assertEqual(members,installed["members"])
            self.assertEqual(len(json.loads(wire)),3)
            self.assertLessEqual(len(wire),65536)
            # Use the actual two configuration shapes, never a production outcome.
            req["spec"]=a.read(a.w.inputs.SPEC)
            req["accepted_inputs"]=a.read(a.w.inputs.JOIN_INPUTS)
            item=a.descriptor(req,case,NODE)
            args=a.arguments(item)
            tokens=shlex.split(args[args.index("--cmd")+1])
            packed=tokens[tokens.index("--request")+1]
            self.assertEqual(a.w.decode_request(packed),req)
            self.assertEqual(tokens[-1],"--write")
            self.assertEqual(args[args.index("--ram-resource-family")+1],item["signature"])
            self.assertLessEqual(len(a.subprocess.list2cmdline(args)),7600)
            raw=[s.replace(packed,shlex.quote(a.compact(req))) for s in args]
            self.assertGreater(len(a.subprocess.list2cmdline(raw)),8191)

    def test_pending_case_never_installs_or_submits(self):
        with patch.object(a.binding,"request",side_effect=ValueError("missing decision")), \
             patch.object(Path,"exists",return_value=False),patch.object(a,"save") as save, \
             patch.object(a.access,"KeyObservationSession") as session,patch.object(a.subprocess,"run") as run:
            for f,args in ((a.install,(L1,)),(a.submit,(L2,NODE))):
                with self.assertRaisesRegex(ValueError,"missing decision"):
                    f(*args)
            save.assert_not_called()
            run.assert_not_called()
            session.assert_not_called()

    def test_one_node_one_signature_then_follow_only(self):
        req, prepared=fixture(L2)
        item=a.descriptor(req,L2,NODE)
        facts=synthetic(a.admission.request(NODE,L2,req,prepared))
        row=queue_row(item,ram_resource_family=item["signature"])
        reply=SimpleNamespace(returncode=0,stdout="submitted t99999",stderr="")
        with patch.object(a.binding,"request",return_value=req),patch.object(a,"read",return_value=prepared), \
             patch.object(Path,"exists",return_value=False) as exists,patch.object(a,"save"), \
             patch.object(a.prior,"no_existing") as absent,patch.object(a.access,"KeyObservationSession"), \
             patch.object(a.c.protocol,"keys"),patch.object(a.access.transport,"python_command",return_value="mock"), \
             patch.object(a,"retain",return_value=facts),patch.object(a.records,"exact_queue_records",return_value={"t99999":row}), \
             patch.object(a.subprocess,"run",return_value=reply) as run:
            result=a.submit(L2,NODE)
            self.assertEqual(result["task_id"],"t99999")
            self.assertFalse(result["scientific_acceptance"])
            self.assertEqual(absent.call_count,2)
            self.assertIn("--no-auto-requeue",run.call_args.args[0])
            exists.return_value=True
            with self.assertRaisesRegex(RuntimeError,"consumed"):
                a.submit(L2,NODE)
            self.assertEqual(run.call_count,1)
            with self.assertRaisesRegex(ValueError,"memory family"):
                a.match(dict(row,ram_resource_family="other"),item,"t99999")

    def test_deferred_and_wrong_exit_no_first_copy(self):
        req,_=fixture(L1)
        item=a.descriptor(req,L1,NODE)
        rec=dict(item,state=a.c.original.SUBMITTED,task_id="t99999",result_sync=False,scientific_acceptance=False)
        row=queue_row(item,ram_resource_family=item["signature"],status="running",terminal_transition_deferred=True)
        wrong=dict(task_id="t99999",node=NODE,original_exit_code=0,original_exit_token_matches=False)
        with patch.object(a.binding,"request",return_value=req),patch.object(a,"read",return_value=rec), \
             patch.object(a,"save"),patch.object(Path,"exists",return_value=False),patch.object(Path,"mkdir") as mkdir, \
             patch.object(a.records,"exact_queue_records",return_value={"t99999":row}),patch.object(a.c.protocol,"keys"), \
             patch.object(a.access,"KeyObservationSession") as session,patch.object(a.access.transport,"python_command"), \
             patch.object(a,"retain",return_value=wrong):
            self.assertEqual(a.collect(L1)["state"],a.c.original.NOT_TERMINAL)
            row.update(status="done",terminal_transition_deferred=None,launch_fail_count=1)
            with self.assertRaisesRegex(RuntimeError,"ambiguous map launch"):
                a.collect(L1)
            session.assert_not_called()
            row.update(launch_fail_count=0)
            with self.assertRaisesRegex(RuntimeError,"different original exit"):
                a.collect(L1)
            mkdir.assert_not_called()

    def test_two_grid_summary_accepts_real_publisher_shape_only(self):
        for case in (L1,L2):
            req,_=fixture(case)
            source=mock_orders(case)
            mapping=a.w.expansion.build_expansion(**source)
            original=source["pilot"]
            req["spec"]=source["spec"]
            n=original["computed_owner_coordinates"]
            for role in ("original","checked"):
                req[role].update(computed_owner_coordinates=n,aliases=original["nominal_conditions"]-n)
            req["original"]["daily_columns"]=2*n
            wanted=a.w.expected(case,req,"t99999",NODE)
            report=dict(wanted,**a.w.summarize(mapping,original),elapsed_seconds=1.2,peak_rss_kib=84000,map_bytes=9000)
            a.check_summary(report,wanted,req)
            for change in (dict(random_draws_per_group=98),dict(controls=[]),dict(nominal_weights_exact=False),
                           dict(control_rows_reusing_work=0),dict(verification_task_id="t99912")):
                with self.assertRaises(ValueError):
                    a.check_summary(dict(report,**change),wanted,req)
            for index,field in ((5,"pilot_owners_reused"),(-1,"full_set_reference_rows"),(0,"new_alias_rows")):
                rows=[dict(r) for r in report["by_budget"]]
                rows[index][field]+=1
                with self.assertRaisesRegex(ValueError,"alias"):
                    a.check_summary(dict(report,by_budget=rows),wanted,req)
