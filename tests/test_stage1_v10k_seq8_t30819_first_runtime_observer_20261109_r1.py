"""Three first contracts for the new t30819 runtime observation only."""
import ast
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts/revision"))
import observe_stage1_v10k_seq8_t30819_first_runtime_once_20261109_r1 as observer


class NewTaskRuntimeObservation(unittest.TestCase):
    def test_exact_new_receipt_source_scope_and_not_started_no_session(self):
        c=observer.dispatch.context();receipt=observer.dispatch.load(c,"receipt")
        task=dict(id=observer.TASK,signature=c["signature"],cmd=receipt["command"],cwd=observer.dispatch.ROOT,
            cpu_cores=12,ram_mb=65536,allowed_nodes=[observer.NODE],max_auto_retry=0,node=None,status="queued")
        self.assertEqual(observer.candidate(receipt,task),"NOT_STARTED_NO_SESSION")
        task.update(node="node002",status="running",exit_status_path="/tmp/scheduleurm_exit_t30819_fixture.status",
            exit_status_token="fixture",log_path="/tmp/sched_t30819.log")
        self.assertEqual(observer.candidate(receipt,task),"STARTED_CANDIDATE")
        wanted=observer.expected_metadata(observer.dispatch.load(c,"manifest"))
        self.assertEqual((wanted["scheduler_task_id"],wanted["run_id"],wanted["prefix"]),
            ("t30819",observer.RUN,"all4_w10_09875000_09906250_recert_r4"))
        self.assertIsNone(wanted["preceding_comparison_task"])
        ast.parse(observer.SOURCE,feature_version=(3,10))
        self.assertIn("saved_worker_runtime_metadata_only=True",observer.SOURCE)
        self.assertIn("'solver.stdout.log':stdout_head",observer.SOURCE)
        self.assertNotIn("('scheduler.log',pathlib.Path(log_path))",observer.SOURCE)
        self.assertNotIn("('solver.time.txt',",observer.SOURCE)
        self.assertIn("stream.read(8192)",observer.SOURCE)

    def test_actual_original_mapping_and_missing_marker_are_separate_facts(self):
        namespace=dict(json=json)
        exec(observer.LOG_SOURCE,namespace)
        binding=dict(event="scientific_runtime_binding",
            new_slepc_mapped=observer.dispatch.worker.NEW_LIBRARY.as_posix(),
            original_petsc_mapped=observer.dispatch.worker.PETSC_LIBRARY.as_posix(),
            mapped_before_scientific_cache_and_matrix=True)
        head=json.dumps(binding)+"\n"+observer.dispatch.worker.MARKER+" outer=1 inner=1\n"
        report=dict(worker_exit=None,original_scheduler_exit=None,
            tails={"solver.stdout.log":{"head":head}},latest_heartbeat=None)
        report["logged_runtime_evidence"]=namespace["logged_runtime_evidence"](report)
        self.assertTrue(report["logged_runtime_evidence"]["sufficient_for_library_and_inner_runtime_only"])
        report["tails"]["solver.stdout.log"]["head"]=json.dumps(binding)
        report["logged_runtime_evidence"]=namespace["logged_runtime_evidence"](report)
        self.assertFalse(report["logged_runtime_evidence"]["actual_inner_marker_observed"])
        self.assertTrue(report["logged_runtime_evidence"]["missing_marker_is_not_failure"])
        self.assertTrue(report["logged_runtime_evidence"]["new_library_mapping_observed"])

    def test_no_process_or_environment_fallback_and_conditional_small_wrapper_log(self):
        self.assertNotIn("/proc",observer.SOURCE)
        self.assertNotIn("environ",observer.SOURCE)
        self.assertIn("if report['receipt'] is None:report['tails']['scheduler.log']=tail",observer.SOURCE)
        namespace=dict(json=json);exec(observer.LOG_SOURCE,namespace)
        result=namespace["logged_runtime_evidence"]({"tails":{"solver.stdout.log":{"head":""}}})
        self.assertFalse(result["new_library_mapping_observed"])
        self.assertFalse(result["actual_inner_marker_observed"])
        self.assertTrue(result["missing_marker_is_not_failure"])


if __name__=="__main__":unittest.main()
