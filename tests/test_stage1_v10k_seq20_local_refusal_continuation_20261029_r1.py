"""FIRST narrow RAM contracts for the one concrete seq20 local refusal."""
import copy
import importlib.util
import io
import os
from pathlib import Path
import unittest
from unittest import mock

SOURCE = Path(__file__).resolve().parents[1] / "scripts/revision/continue_stage1_v10k_seq20_local_refusal_once_20261029_r1.py"
SPEC = importlib.util.spec_from_file_location("seq20_specific_refusal_continuation", SOURCE)
q = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(q)


def refusal_fixture():
    trace = ('  File "command.py", line 92, in cmd_submit\n    with deps.state_lock():\n'
        '  File "locks.py", line 72, in _ensure_lock_file\n    path.touch()\n'
        "PermissionError: [Errno 13] Permission denied: " + repr(str(q.original.records.STATE / ".lock")) + "\n")
    result = dict(returncode=1, uncertain=False, stdout="", stderr=trace)
    proof = dict(state="PASS_CLASSIFICATION_LOCAL_STATE_LOCK_PERMISSION_REFUSAL_BEFORE_TASK_CREATION_ONLY",
        independent="PASS", target_key="seq20_right", run_id=q.RUN, new_task_created_by_failed_invocation=False,
        canonical_queue_evidence=dict(state_root=q.original.records.STATE.as_posix()))
    return result, proof


class NewSeq20ContinuationContracts(unittest.TestCase):
    def test_only_exact_precreation_permission_refusal_is_eligible(self):
        result, proof = refusal_fixture()
        q.validate_refusal(result, proof)
        for changes in (dict(returncode=2), dict(uncertain=True), dict(stdout="submitted t999"),
                dict(stderr=result["stderr"].replace("path.touch()", "write_queue()"))):
            bad = dict(result, **changes)
            with self.assertRaises(RuntimeError):
                q.validate_refusal(bad, proof)
        for changes in (dict(target_key="seq14_right"), dict(new_task_created_by_failed_invocation=True),
                dict(canonical_queue_evidence=dict(state_root="C:/alternate-state"))):
            with self.assertRaises(RuntimeError):
                q.validate_refusal(result, dict(proof, **changes))

    def test_single_run_resource_hold_stops_submit_and_failure_cleans_all_passwords(self):
        saved = []
        with mock.patch.object(q, "bound_original", return_value={"key": "seq20_right"}), \
                mock.patch.object(q, "path") as fake_path, mock.patch.object(q, "save", side_effect=lambda *row: saved.append(row)), \
                mock.patch.object(q, "fresh_prepare", return_value=q.held("measured cores unavailable")), \
                mock.patch.object(q, "submit") as submit:
            fake_path.return_value.exists.return_value = False
            result = q.run_once()
            submit.assert_not_called()
            self.assertEqual(result["state"], "SEQ20_LINKED_EXPECTED_ADMISSION_HOLD_NO_ACTUAL_SUBMISSION")
            self.assertEqual(saved[0][0], "run_intent")
        for name in q.original.access.PASSWORD_ENVIRONMENTS:
            os.environ[name] = "synthetic-secret"
        with mock.patch.object(q, "run_once", side_effect=RuntimeError("selected request failed")), \
                mock.patch.object(q, "save") as save, mock.patch("builtins.print"):
            self.assertEqual(q.main(["--execute"]), 2)
            self.assertEqual(save.call_args.args[0], "disposition")
        self.assertTrue(all(name not in os.environ for name in q.original.access.PASSWORD_ENVIRONMENTS))

    def test_new_cli_result_and_only_missing_original_receipt_share_unchanged_namespace(self):
        c = q.original.context("seq20_right")
        prepared = dict(command="frozen-original-scientific-command", allowed_nodes=["node002"], run_id=q.RUN)
        argv = [q.original.records.CLI, "submit", "unchanged-original-argv"]
        actual = dict(signature=c["signature"], cmd=prepared["command"], cwd=q.original.ROOT,
            cpu_cores=12, ram_mb=65536, allowed_nodes=["node002"], max_auto_retry=0)
        saved = []
        seen = {}
        buffers = {}
        class Writer(io.StringIO):
            def __init__(self, name):
                super().__init__(); self.name = name
            def close(self):
                if not self.closed:
                    buffers[self.name] = self.getvalue().encode()
                super().close()
        class MemoryPath:
            def __init__(self, name):
                self.name = str(name)
            def exists(self):
                return False
            def open(self, mode, **kwargs):
                if mode == "x":
                    return Writer(self.name)
                if mode == "rb":
                    return io.BytesIO(buffers[self.name])
                raise AssertionError("only this attempt's scalar output capture is mocked")
        class Process:
            def __init__(self, command, **kwargs):
                seen.update(command=command, **kwargs)
                kwargs["stdout"].write("submitted t39999 cpu=12 ram=65536MB\n")
                kwargs["stdout"].flush()
            def wait(self, timeout):
                return 0
        with mock.patch.object(q, "Path", MemoryPath), \
                mock.patch.object(q, "bound_original", return_value=c), \
                mock.patch.object(q, "save", side_effect=lambda *row: saved.append(row)), \
                mock.patch.object(q.original, "save") as canonical_save, \
                mock.patch.object(q.original, "submission_argv", return_value=argv), \
                mock.patch.object(q.original.records, "exact_queue_records", return_value={"t39999": actual}), \
                mock.patch.object(q.subprocess, "Popen", Process):
            receipt = q.submit(c, copy.deepcopy(prepared))
        self.assertEqual(seen["command"], argv)
        self.assertEqual(seen["env"]["SCHEDULEURM_STATE_DIR"], str(q.original.records.STATE))
        self.assertEqual(seen["env"]["SCHEDULEURM_NODES_FILE"], str(q.original.records.STATE / "nodes.json"))
        self.assertEqual([row[0] for row in saved], ["submission_intent", "submission_result", "receipt"])
        self.assertEqual(canonical_save.call_args.args, (c, "receipt", receipt))
        self.assertEqual(receipt["task_id"], "t39999")
        self.assertFalse(receipt["scientific_acceptance"])
        self.assertFalse(receipt["result_sync"])


if __name__ == "__main__":
    unittest.main()
