"""FIRST two new memory contracts for staged r2 recovery, never real dispatch."""
import ast
import copy
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LOCAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOCAL / "scripts/revision"))
import prepare_submit_stage1b_epa_88101_boundaries_once_20261101_r2 as control


def reconciliation_fixture():
    ids = ["t26109", "t26110", "t26111", "t26112", "t26113", "t26114", "t26115"]
    record = dict(state="SEVEN_ORIGINAL_FAILURES_RECONCILED_SAME_PATH_INTERFACE_BUG", results=[dict(task_id=task, case=case,
        node="node003", original_exit_code=1, original_exit_token_matches=True, complete_small_log=True, log_bytes=1825,
        classification="SAME_PUREPOSIXPATH_MMAP_RESOLVE_INTERFACE_BUG", evidence="logs/memory_" + task + "_original_failure.json")
        for task, case in zip(ids, control.REMAINING)])
    review = dict(state="PASS_SEVEN_ORIGINAL_FAILURES_SAME_PATH_FIX_ONLY", tasks=ids,
        source_repair_scope="TWO_MMAP_ARGUMENTS_CONCRETE_PATH_ONLY", scientific_acceptance=False)
    return {control.RECONCILIATION: record, control.RECONCILIATION_REVIEW: review}


class NewStagedRecoveryContracts(unittest.TestCase):
    def test_reconciliation_requires_exact_seven_records_and_independent_review(self):
        records = reconciliation_fixture()
        with patch.object(control, "read_record", side_effect=lambda path: records[str(path)]):
            self.assertEqual(len(control.require_reconciled()["results"]), 7)
            wrong = copy.deepcopy(records); wrong[control.RECONCILIATION]["results"][-1]["task_id"] = "t26109"
            with patch.object(control, "read_record", side_effect=lambda path: wrong[str(path)]):
                with self.assertRaisesRegex(RuntimeError, "seven original failures"):
                    control.require_reconciled()
        with patch.object(control, "read_record", side_effect=FileNotFoundError("real reconciliation absent")), \
             patch.object(control.access, "KeyObservationSession") as session, patch.object(control, "save") as save:
            with self.assertRaises(FileNotFoundError):
                control.prepare()
            session.assert_not_called(); save.assert_not_called()
        ast.parse(Path(control.__file__).read_bytes(), feature_version=(3, 10))

    def test_first_then_remaining_only_with_real_first_acceptance_and_no_replay(self):
        nodes = ["node003"]
        prepared = dict(tasks=[control.task(case, nodes) for case in control.worker.CASES], prepared_at_epoch=time.time())
        first = dict(prepared["tasks"][0], state="OWN_VIEW_BOUNDARY_SUBMITTED_NOT_ACCEPTED", task_id="t900001", scientific_acceptance=False)
        item = prepared["tasks"][0]
        actual = dict(signature=item["signature"], cmd=item["command"], cwd=control.ROOT,
            cpu_cores=1, ram_mb=4096, allowed_nodes=nodes, max_auto_retry=0)
        with patch.object(control, "require_unattempted") as unattempted, patch.object(control, "save") as save, \
             patch.object(control.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="submitted t900001\n", stderr="")) as run, \
             patch.object(control.records, "exact_queue_records", return_value={"t900001": actual}) as exact:
            self.assertEqual(control.submit_items([item]), [first])
            unattempted.assert_called_once_with((control.FIRST,))
            run.assert_called_once(); exact.assert_called_once_with(["t900001"])
            self.assertEqual(save.call_args.args[1], first)
            self.assertEqual([call.args[0] for call in save.call_args_list], ["submission_" + control.FIRST + suffix for suffix in ("_intent", "_result", "_receipt")])
        accepted = dict(state="ACCEPTED_R2_FIRST_OWN_FIT_BOUNDARY_ONLY", case=control.FIRST, task_id=first["task_id"], node="node003",
            schema=control.NAME, source_task_id="t24652", output=first["output"], manifest=first["output"] + "/manifest.json",
            original_exit_code=0, original_exit_token_matches=True, first_copy_bytes_compared=True,
            runtime=dict(python="3.10.14", numpy="2.1.3"), retained_stations=76, train_rows=35064, graph_or_guidance_accepted=False)
        receipt_path = str(Path(str(control.BASE) + ".submission_" + control.FIRST + "_receipt.json").relative_to(control.LOCAL))
        first_records = {receipt_path: first, **{path: dict(accepted, **{role: "PASS"}) for role, path in control.FIRST_ACCEPTANCE.items()}}
        with patch.object(control, "read_record", side_effect=lambda path: first_records[str(path)]):
            self.assertEqual(control.require_first_accepted(prepared), first)
        wrong_first = copy.deepcopy(first_records)
        wrong_first[control.FIRST_ACCEPTANCE["independent"]]["runtime"]["numpy"] = "2.4.3"
        with patch.object(control, "read_record", side_effect=lambda path: wrong_first[str(path)]):
            with self.assertRaisesRegex(RuntimeError, "main and independent acceptance"):
                control.require_first_accepted(prepared)
        with patch.object(control, "require_reconciled"), patch.object(control, "definition", return_value={}), \
             patch.object(control, "prepared_tasks", return_value=prepared), patch.object(control, "submit_items", return_value=[first]) as submit, \
             patch.object(control, "save"):
            report = control.submit_first()
            self.assertEqual(report["case"], "L1__full_training")
            self.assertEqual([item["case"] for item in submit.call_args.args[0]], [control.FIRST])
        with patch.object(control, "require_reconciled"), patch.object(control, "definition", return_value={}), \
             patch.object(control, "prepared_tasks", return_value=prepared), \
             patch.object(control, "require_first_accepted", side_effect=FileNotFoundError("first accepted original missing")), \
             patch.object(control, "refresh_remaining") as refresh, patch.object(control, "submit_items") as submit:
            with self.assertRaises(FileNotFoundError):
                control.continue_remaining()
            refresh.assert_not_called(); submit.assert_not_called()
        remaining = [control.task(case, nodes) for case in control.REMAINING]
        receipts = [dict(item, state="OWN_VIEW_BOUNDARY_SUBMITTED_NOT_ACCEPTED", task_id="t90000" + str(i + 2), scientific_acceptance=False)
            for i, item in enumerate(remaining)]
        with patch.object(control, "require_reconciled"), patch.object(control, "definition", return_value={}), \
             patch.object(control, "prepared_tasks", return_value=prepared), patch.object(control, "require_first_accepted", return_value=first), \
             patch.object(control, "require_unattempted"), patch.object(control, "refresh_remaining", return_value=remaining), \
             patch.object(control, "submit_items", return_value=receipts) as submit, patch.object(control, "save"):
            report = control.continue_remaining()
            self.assertFalse(report["first_case_recomputed"])
            self.assertEqual(tuple(item["case"] for item in submit.call_args.args[0]), control.REMAINING)
        with patch.object(control.records, "queue_tasks", return_value=[dict(signature=control.PREFIX + control.FIRST)]), \
             patch.object(Path, "exists", return_value=False):
            control.require_unattempted(control.REMAINING)
            with self.assertRaisesRegex(RuntimeError, "actual identity"):
                control.require_unattempted((control.FIRST,))
        with self.assertRaisesRegex(RuntimeError, "only the first natural view"):
            control.submit_items(prepared["tasks"])
        self.assertEqual(len(control.source_inputs(control.REMAINING)), 38)


if __name__ == "__main__":
    unittest.main()
