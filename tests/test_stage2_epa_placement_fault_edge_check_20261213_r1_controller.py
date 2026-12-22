"""In-memory edge scoring records and queue only; exercise the stored check hand-off."""
import json
from pathlib import Path
import shlex
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import submit_stage2_epa_placement_fault_edge_check_once_20261213_r1 as a
from tests.test_stage2_epa_placement_fault_edge_20261213_r1_controller import synthetic, L1, L2, NODE, queue_row
from tests.test_stage2_epa_placement_fault_shard_check_admission_20261213_r1 import fixture, query, facts


def edge_records(case):
    part,pilot,*_ = synthetic(case)
    task = "t99998"
    item = a.edge.descriptor(part,case,NODE)
    wanted = a.edge.w.expected(case,part,task,NODE)
    n = wanted["computed_owner_coordinates"]
    diag = dict(maximum_normalized_backward_error=1e-13,maximum_conservative_forward_error_bound=1e-10)
    arrays = {k+".npy":dict(shape=[365,2*n],dtype="int64" if k=="valid_count" else "float64")
              for k in ("model_sse","valid_count","matched_reference_sse")}
    arrays["day_start_us.npy"] = dict(shape=[365],dtype="int64")
    report = dict(wanted,source_tasks=pilot["source_tasks"],artifacts=arrays,nominal_reference_rows=n+1,
                  random_reference_rows=n,leverage_reference_rows=1,alias_rows=1,diagnostic_maxima=diag,
                  input_blocks=0,output_blocks=500,elapsed_seconds=27.,cpu_seconds=25.,worker_peak_rss_KiB=291030)
    key = a.edge.key_for(case,part)
    copy = {k:wanted[k] for k in ("case","shard","node","map_task_id","pilot_task_id","verification_task_id")}
    copy.update(state="SHARD_FIRST_COPY_PENDING_STORED_CHECK",task_id=task,original_exit_code=0,
                original_exit_token_matches=True,first_copy_bytes_compared=True,scientific_acceptance=False,
                original=f"{a.edge.BASE}_originals/{case}/{item['shard']}/complete.json",
                original_bytes=len(json.dumps(report).encode()))
    rec = dict(item,state=a.c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
    return part,pilot,{a.edge.path(key,"receipt"):rec, a.edge.path(key,"first_copy"):copy,
                       a.edge.path(case+".edge","collect.disposition"):copy.copy(), copy["original"]:report}


class StoredEdge(TestCase):
    def test_both_handoffs_and_disposition(self):
        wire,members = a.pack()
        self.assertEqual([m["name"] for m in json.loads(wire)],list(a.admission.NAMES))
        self.assertEqual(len(members),2)
        for case in (L1,L2):
            part,pilot,rows = edge_records(case)
            with patch.object(a.edge,"first",return_value=part), patch.object(a.edge,"pilot_report",return_value=pilot), \
                    patch.object(a,"read",side_effect=rows.__getitem__):
                req = a.original(case)
                item = a.descriptor(req)
                args = a.arguments(item)
                tokens = shlex.split(args[args.index("--cmd")+1])
                self.assertEqual(a.maps.w.decode_request(tokens[tokens.index("--request")+1]),req)
                self.assertEqual(item["allowed_nodes"],[NODE])
                self.assertEqual(item["shard_task_id"],"t99998")
                self.assertLessEqual(len(a.subprocess.list2cmdline(args)),7600)
                rows[a.edge.path(case+".edge","collect.disposition")]["original_exit_code"] = 1
                with self.assertRaisesRegex(ValueError,"collection incomplete"):
                    a.original(case)

    def test_original_only_and_capacity(self):
        req,installed,history = fixture()
        q = query(req,installed,history)
        case = q["case"]
        item = a.descriptor(req)
        row = queue_row(item,ram_resource_family=item["signature"])
        reply = SimpleNamespace(returncode=0,stdout="submitted t99999",stderr="")
        with patch.object(a,"original",return_value=req), patch.object(a,"read",return_value=installed), \
                patch.object(a.admission,"request",return_value=q), patch.object(a,"save") as save, \
                patch.object(a.prior,"no_existing"), patch.object(a.access,"KeyObservationSession") as session, \
                patch.object(a.c.protocol,"keys"), patch.object(a.access.transport,"python_command"), \
                patch.object(a,"retain",side_effect=[dict(facts(q),mem_available_kib=1024),facts(q)]), \
                patch.object(a.records,"exact_queue_records",return_value={"t99999":row}), \
                patch.object(a.subprocess,"run",return_value=reply) as run:
            with patch.object(Path,"glob",return_value=[Path("existing.submission_intent.json")]):
                with self.assertRaisesRegex(RuntimeError,"follow original"):
                    a.submit(case)
                session.assert_not_called()
            with patch.object(a,"unclaimed"):
                with self.assertRaises(ValueError):
                    a.submit(case)
                run.assert_not_called()
                self.assertEqual(save.call_args_list[0].args[1],"submission_intent")
                result = a.submit(case)
                self.assertEqual(result["task_id"],"t99999")
                self.assertFalse(result["scientific_acceptance"])
                run.assert_called_once()

    def test_no_collection_on_pending_or_ambiguous_launch(self):
        req,*_ = fixture()
        item = a.descriptor(req)
        rec = dict(item,state=a.c.original.SUBMITTED,task_id="t99999",result_sync=False,scientific_acceptance=False)
        row = queue_row(item,status="queued",node=None,ram_resource_family=item["signature"])
        with patch.object(a,"original",return_value=req),patch.object(a,"read",return_value=rec), \
                patch.object(Path,"exists",return_value=False),patch.object(a.access,"KeyObservationSession") as session, \
                patch.object(a.records,"exact_queue_records",return_value={"t99999":row}):
            self.assertEqual(a.collect(item["case"])["state"],a.c.original.NOT_TERMINAL)
            row.update(status="done",node=item["node"],launch_fail_count=1)
            with self.assertRaisesRegex(RuntimeError,"ambiguous"):
                a.collect(item["case"])
            session.assert_not_called()

    def test_saved_fields_distinguish_ids_counts_and_status(self):
        req,*_ = fixture()
        expected = dict(a.w.specification(req,a.edge.w)["expected_complete"],scheduler_task_id="t99999")
        report = dict(expected,elapsed_seconds=2.6,worker_peak_rss_KiB=74328)
        a.check_summary(report,expected)
        for bad in (dict(task_id="t99999"),dict(valid_counts=[0,1]),dict(alias_rows=-1),dict(elapsed_seconds=0),
                    dict(worker_peak_rss_KiB=4096*1024+1),dict(scientific_acceptance=True)):
            with self.assertRaises(ValueError):
                a.check_summary(dict(report,**bad),expected)


class OriginalCheckHistory(TestCase):
    """The verification task, not its upstream scoring worker, had this probe failure."""
    def run_case(self, change=None):
        from scripts.revision import stage2_epa_probe_history_20261214_r1 as history
        from tests.test_stage2_epa_probe_history_20261214_r1 import example
        task = "t46148"
        row, receipt, intent, events = example(task)
        self.assertEqual([e["ts"] for e in events[:2]], [1797191187.815418, 1797191187.911049])
        item = dict(intent, case=L1, shard="k0053_0000_0024", shard_task_id="t46142", output="/out")
        receipt.update(item, state=a.c.original.SUBMITTED, result_sync=False, scientific_acceptance=False)
        row.update(item, protect_from_auto_eviction=True, skip_launch_staging=True, est_vram_mb=0,
                   ram_resource_family=item["signature"])
        wanted = dict(task_id="t46142", map_task_id="map", pilot_task_id="pilot", verification_task_id="check")
        review = dict(task=task, independent="PASS", controller=a.CTRL, python_exit=0)
        if change == "extra":
            events.insert(2, events[1])
        elif change == "lost_ack":
            events[1]["payload"]["error"] = "launch timeout"
        elif change == "upstream":
            wanted["task_id"] = "t46143"
        elif change == "unreviewed":
            review["independent"] = "HOLD"

        def original(actual, watcher):
            self.assertEqual(watcher, a.records.STATE / "logs/watcher.log")
            return history.reconcile(actual, receipt, intent, events)

        with patch.object(a, "original"), patch.object(a, "descriptor", return_value=item), \
                patch.object(a, "read", side_effect=[receipt, review]), patch.object(Path, "exists", return_value=False), \
                patch.object(a.records, "exact_queue_records", return_value={task:row}), \
                patch.object(a.w, "specification", return_value=dict(expected_complete=wanted)), \
                patch.object(history, "original", side_effect=original), patch.object(a, "save") as save, \
                patch.object(a.access.transport, "python_command", side_effect=StopIteration), \
                patch.object(a.access, "KeyObservationSession") as session:
            # Stop at first command construction: no transport or real files.
            if change:
                with self.assertRaises(ValueError):
                    a.collect(L1)
                save.assert_not_called()
            else:
                with self.assertRaises(StopIteration):
                    a.collect(L1)
                save.assert_called_once()
                key, label, record = save.call_args.args
                self.assertEqual((key, label), (L1+".k0053_0000_0024", "readback_intent"))
                self.assertEqual(record["probe_history"]["task_id"], task)
                self.assertEqual(record["probe_history"]["events"], [e["type"] for e in events])
                self.assertFalse(record["probe_history"]["worker_exit_observed"])
            session.assert_not_called()

    def test_retain_verified_original_attempt(self):
        self.run_case()

    def test_reject_uncertain_or_extra_attempt(self):
        for change in ("lost_ack", "extra"):
            with self.subTest(change=change):
                self.run_case(change)

    def test_require_original_score_and_review(self):
        for change in ("upstream", "unreviewed"):
            with self.subTest(change=change):
                self.run_case(change)
