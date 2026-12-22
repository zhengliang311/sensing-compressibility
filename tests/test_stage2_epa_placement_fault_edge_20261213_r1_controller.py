"""Synthetic first-range, submission and intake; no real validation inputs or queue."""
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import json
import shlex

from scripts.revision import submit_stage2_epa_placement_fault_edge_once_20261213_r1 as a
from tests.test_stage2_epa_placement_fault_shard_admission_20261213_r1 import fixture, query, facts
from tests.test_sensing_v3_operational_folds_20261213_r1 import queue_row


L1,L2 = a.w.COUNTS
NODE = "node001"


def synthetic(case):
    dummy,copy,installed = fixture(case)
    m = dummy["map_report"]
    width = 24 if case==L1 else 16
    m["owner_counts"] = {"placement_pilot":width}
    m["by_budget"][-2]["new_owners"] = 400
    pilot = dict(scheduler_task_id=m["pilot_task_id"],case=case,computed_owner_coordinates=width,
                 elapsed_seconds=10.,worker_peak_rss_KiB=91000,source_tasks={"placement":"t99982"})
    with patch.object(a.plan,"accepted_map",return_value=m),patch.object(a,"pilot_report",return_value=pilot):
        req = a.first(case)
    return req,pilot,copy,installed


class Edge(TestCase):
    def test_largest_nonfull_once_and_payload(self):
        wire, members = a.pack()
        for case,k,width in [(L1,53,24),(L2,218,16)]:
            req,_,_,installed = synthetic(case)
            self.assertEqual([x["name"] for x in json.loads(wire)],list(a.admission.NAMES))
            self.assertEqual(members,installed["members"])
            item = a.descriptor(req,case,NODE)
            self.assertEqual((item["budget"],item["start"],item["stop"]),(k,0,width))
            args = a.arguments(item)
            tok = shlex.split(args[args.index("--cmd")+1])
            self.assertEqual(a.maps.w.decode_request(tok[tok.index("--request")+1]),req)
            self.assertEqual(args[args.index("--ram-resource-family")+1],item["signature"])
            self.assertLessEqual(len(a.subprocess.list2cmdline(args)),7600)
            with self.assertRaises(ValueError):
                a.descriptor(dict(req,start=1),case,NODE)
            with patch.object(Path,"glob",return_value=[Path("incomplete.submission_intent.json")]), \
                    patch.object(a,"first",return_value=req),patch.object(a.access,"KeyObservationSession") as session:
                with self.assertRaisesRegex(RuntimeError,"follow original"):
                    a.submit(case,NODE)
                session.assert_not_called()

    def test_block_without_map_or_fresh_resources(self):
        with patch.object(a.plan,"accepted_map",side_effect=ValueError("missing map")), \
                patch.object(a.access,"KeyObservationSession") as session:
            with self.assertRaisesRegex(ValueError,"missing map"):
                a.install(L1)
            with self.assertRaisesRegex(ValueError,"missing map"):
                a.submit(L1,NODE)
            session.assert_not_called()
        req,_,cp,installed=synthetic(L1)
        q=query(L1,req,cp,installed)
        reply=SimpleNamespace(returncode=0,stdout="submitted t99999",stderr="")
        item=a.descriptor(req,L1,NODE)
        row=queue_row(item,ram_resource_family=item["signature"])
        with patch.object(a,"first",return_value=req),patch.object(a,"unclaimed"),patch.object(a,"read",return_value=installed), \
                patch.object(a.admission,"request",return_value=q),patch.object(a,"save") as save, \
                patch.object(a.prior,"no_existing"),patch.object(a.access,"KeyObservationSession"), \
                patch.object(a.c.protocol,"keys"),patch.object(a.access.transport,"python_command"), \
                patch.object(a,"retain",side_effect=[dict(facts(q),mem_available_kib=2048),facts(q)]), \
                patch.object(a.records,"exact_queue_records",return_value={"t99999":row}), \
                patch.object(a.subprocess,"run",return_value=reply) as run:
            with self.assertRaisesRegex(ValueError,"resources"):
                a.submit(L1,NODE)
            run.assert_not_called()
            self.assertEqual(save.call_args_list[0].args[1],"submission_intent")
            result=a.submit(L1,NODE)
            self.assertEqual(result["task_id"],"t99999")
            self.assertFalse(result["scientific_acceptance"])
            run.assert_called_once()

    def test_nonterminal_and_duplicate_launch_have_no_readback(self):
        req,*_=synthetic(L2)
        item=a.descriptor(req,L2,NODE)
        rec=dict(item,state=a.c.original.SUBMITTED,task_id="t99999",result_sync=False,scientific_acceptance=False)
        row=queue_row(item,status="running",ram_resource_family=item["signature"])
        with patch.object(a,"first",return_value=req),patch.object(a,"read",return_value=rec), \
                patch.object(Path,"exists",return_value=False),patch.object(a.access,"KeyObservationSession") as session, \
                patch.object(a.records,"exact_queue_records",return_value={"t99999":row}):
            self.assertEqual(a.collect(L2)["state"],a.c.original.NOT_TERMINAL)
            row.update(status="done",launch_fail_count=1)
            with self.assertRaisesRegex(RuntimeError,"ambiguous"):
                a.collect(L2)
            session.assert_not_called()

    def test_alias_count_shapes_io_and_numerical_scope(self):
        req,pilot,*_=synthetic(L2)
        wanted=a.w.expected(L2,req,"t99998",NODE)
        artifacts={k+".npy":dict(shape=[365,32],dtype="int64" if k=="valid_count" else "float64")
                   for k in ("model_sse","valid_count","matched_reference_sse")}
        artifacts["day_start_us.npy"]=dict(shape=[365],dtype="int64")
        diag=dict(maximum_normalized_backward_error=2e-13,maximum_conservative_forward_error_bound=3e-9)
        report=dict(wanted,source_tasks=pilot["source_tasks"],nominal_reference_rows=19,random_reference_rows=18,
                    leverage_reference_rows=1,alias_rows=3,worker_peak_rss_KiB=260000,elapsed_seconds=180.,
                    cpu_seconds=170.,diagnostic_maxima=diag,input_blocks=0,output_blocks=480,artifacts=artifacts)
        with patch.object(a,"pilot_report",return_value=pilot):
            a.check_summary(report,wanted)
            for delta in (dict(input_blocks=-1),dict(alias_rows=0),dict(artifacts={}),dict(valid_counts=[1,2]),
                          dict(diagnostic_maxima=dict(diag,maximum_conservative_forward_error_bound=1e-3))):
                with self.assertRaises(ValueError):
                    a.check_summary(dict(report,**delta),wanted)
